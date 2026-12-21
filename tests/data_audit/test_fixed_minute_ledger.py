"""Check synthetic fixed scores against the invented minute axis, without a model."""
from collections import Counter
from dataclasses import fields, replace
from math import inf, nextafter

import pytest

from tests.data_audit.fixed_cases import fixed_case
from tools.data_audit import gate_fixed
from tools.data_audit.fixed_minutes import project

_METHODS = ('if_current', 'ae_current', 'ae_h30')
_POLICIES = ('P_U', 'P_B', 'P_A')
_ALARMS = {
    'if_current': {138, 141, 143, 146, 178, 181},
    'ae_current': {137, 140, 141, 142, 144, 146, 177, 179},
    'ae_h30': {138, 139, 143, 145, 146, 179, 180, 181},
}
_ATTACK = {108, *range(136, 141), 146, 147, 176, 177, 180, 183}
_ATTEMPT = {143, 181}
_MIXED = {144}
_SCORED = {*range(137, 147), *range(177, 183)}


@pytest.fixture(scope='module')
def source():
    c = fixed_case()
    return c.raw, c.prepared, dict(if_current=c.package, ae_current=c.current, ae_h30=c.h30)


def _truth(index, policy):
    if policy == 'P_U' and index in (_ATTEMPT | _MIXED):
        return 'unknown'
    if index in (_ATTACK | _MIXED) or (policy == 'P_A' and index in _ATTEMPT):
        return 'attack'
    return 'normal'


def _swap_scores(method, source):
    """Two opposite decisions on minutes with the same truth under every policy."""
    from traffic_anomaly.release_if_result_contract import make_release_if_result_package
    from traffic_anomaly.release_model_inputs import pair_release_model_inputs

    def swap(series):
        values = list(series)
        values[137], values[138] = values[138], values[137]
        return tuple(values)

    raw, prepared, slots = source
    package = slots[method]
    r = package.result
    edit = replace(r, scores=swap(r.scores), predictions=swap(r.predictions))
    if method == 'if_current':
        return make_release_if_result_package(pair_release_model_inputs(raw, prepared), edit)
    edit = replace(edit, current_reconstruction_mse=swap(r.current_reconstruction_mse))
    if method == 'ae_h30':
        edit = replace(edit, history_deviation_reconstruction_mse=swap(r.history_deviation_reconstruction_mse))
    return _seal_ae(package, edit)


def _seal_ae(package, edit):
    from traffic_anomaly import release_ae_result_contract as codec

    spec = codec.ReleaseAEResultDeclarations
    metadata = spec(**{f.name: getattr(package.context, f.name) for f in fields(spec)})
    return codec.make_release_ae_result_package(edit, metadata)


@pytest.fixture(scope='module')
def reviewed(source):
    report = gate_fixed.review_fixed_predictions(*source)
    ledger = project(*source, report)
    return report, ledger


def test_exact_minutes_no_calendar_or_unscored_replacement(reviewed):
    report, ledger = reviewed
    assert type(ledger) is list
    assert [row['index'] for row in ledger] == sorted(_SCORED)
    assert report['input_common_minutes'] == 33 and report['input_test_minutes'] == 16
    for row in ledger:
        assert row.keys() == {'index', 'labels', 'methods'}
        assert type(row['index']) is int and set(row['methods']) == set(_METHODS)
        assert row['labels'] == {p: _truth(row['index'], p) for p in _POLICIES}
    assert _ATTACK.difference(row['index'] for row in ledger) == {108, 136, 147, 176, 183}


@pytest.mark.parametrize('method,threshold,above', [
    ('if_current', 5.92, 7.), ('ae_current', 4., 5.), ('ae_h30', 8., 10.),
])
def test_original_scores_components_and_decisions(reviewed, method, threshold, above):
    for row in reviewed[1]:
        expected = row['index'] in _ALARMS[method]
        score = above if expected else threshold
        cell = row['methods'][method]
        assert cell.keys() == {'score', 'threshold', 'prediction', 'current_mse', 'history_mse', 'outcomes'}
        assert type(cell['score']) is type(cell['threshold']) is float
        assert cell['score'] == score and cell['threshold'] == threshold
        assert cell['prediction'] is expected
        if method == 'if_current':
            assert cell['current_mse'] is cell['history_mse'] is None
        elif method == 'ae_current':
            assert cell['current_mse'] == score and cell['history_mse'] is None
        else:
            assert cell['current_mse'] == score - .5 and cell['history_mse'] == score + .5


@pytest.mark.parametrize('method', _METHODS)
@pytest.mark.parametrize('policy', _POLICIES)
def test_per_minute_classification_matches_independent_counts(reviewed, method, policy):
    from sklearn.metrics import confusion_matrix

    report, ledger = reviewed
    original = report['methods'][method]['policies'][policy]
    assert original['calendar_test_minutes'] == 78
    assert original['excluded_unscored_test_minutes'] == 62
    assert original['unscored_by_kind'] == dict(normal=57, attack=5, unknown=0)
    truth, predictions, counts = [], [], Counter()
    for row in ledger:
        i = row['index']
        kind = _truth(i, policy)
        alarm = i in _ALARMS[method]
        labels = row['methods'][method]['outcomes']
        assert set(labels) == set(_POLICIES)
        if kind == 'unknown':
            assert labels[policy] == 'unknown'
        else:
            attack = kind == 'attack'
            truth.append(int(attack))
            predictions.append(int(alarm))
            assert labels[policy] == ('t' if alarm == attack else 'f') + ('p' if alarm else 'n')
        counts[labels[policy]] += 1
    tn, fp, fn, tp = confusion_matrix(truth, predictions, labels=[0, 1]).ravel().tolist()
    matrix = dict(tn=tn, fp=fp, fn=fn, tp=tp)
    assert original['confusion_counts'] == matrix == {key: counts[key] for key in matrix}
    assert counts['unknown'] == original['scored_by_kind']['unknown']
    assert fp / (fp + tn) == original['metrics']['fpr']
    assert fn / (fn + tp) == original['metrics']['fnr']


@pytest.mark.parametrize('method', _METHODS)
def test_same_totals_do_not_authorize_reordered_minutes(source, reviewed, method):
    raw, prepared, slots = source
    package = slots[method]
    swapped = _swap_scores(method, source)
    assert package.identity.context_sha256 == swapped.identity.context_sha256
    assert package.identity.manifest_sha256 != swapped.identity.manifest_sha256
    stale = {**slots, method: replace(package, result=swapped.result)}
    with pytest.raises(ValueError, match='^FIXED_REVIEW_MISMATCH$'):
        gate_fixed.review_fixed_predictions(raw, prepared, stale)
    other = {**slots, method: swapped}
    other_report = gate_fixed.review_fixed_predictions(raw, prepared, other)
    original = reviewed[0]
    for name in _METHODS:
        assert other_report['methods'][name]['policies'] == original['methods'][name]['policies']
    assert project(raw, prepared, other, other_report) == []
    for supplied, detached in ((slots, other_report), (other, original)):
        with pytest.raises(ValueError, match='^FIXED_MINUTES_MISMATCH$'):
            project(raw, prepared, supplied, detached)


def test_same_rounded_score_and_prediction_do_not_authorize_another_package(source, reviewed):
    raw, prepared, slots = source
    package = slots['ae_current']
    original = package.result
    values = list(original.scores)
    assert values[143] == original.threshold and original.predictions[143] is False
    values[143] = nextafter(original.threshold, -inf)
    assert values[143] < original.threshold and format(values[143], '.6g') == '4'
    edit = replace(original, scores=tuple(values), current_reconstruction_mse=tuple(values))
    changed = dict(slots, ae_current=_seal_ae(package, edit))
    report = gate_fixed.review_fixed_predictions(raw, prepared, changed)
    assert report['methods']['ae_current']['policies'] == reviewed[0]['methods']['ae_current']['policies']
    assert project(raw, prepared, changed, report) == []


@pytest.mark.parametrize('status', ['NOT_RUN', 'FAILED', 'TIMEOUT', 'RESOURCE_LIMIT'])
def test_partial_results_remain_summary_only(source, status):
    raw, prepared, slots = source
    partial = dict(slots, ae_h30=status)
    report = gate_fixed.review_fixed_predictions(raw, prepared, partial)
    assert project(raw, prepared, partial, report) == []


def test_alternate_valid_calendar_has_no_minute_details():
    from tests.core.release_if_evaluation_cases import sealed_evaluation_case

    alternate = sealed_evaluation_case()
    slots = dict(if_current=alternate.package, ae_current='NOT_RUN', ae_h30='NOT_RUN')
    args = alternate.raw, alternate.prepared, slots
    report = gate_fixed.review_fixed_predictions(*args)
    assert project(*args, report) == []
