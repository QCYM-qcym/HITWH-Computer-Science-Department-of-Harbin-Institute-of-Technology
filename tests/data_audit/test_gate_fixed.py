"""Three supported saved-result positions must never stand in for all five."""
from dataclasses import replace
import json

import pytest

from tests.core.release_if_evaluation_cases import sealed_evaluation_case
from tests.data_audit.fixed_cases import fixed_case
from tools.data_audit.gate_fixed import review_fixed_predictions


@pytest.fixture(scope='module')
def demo():
    return fixed_case()


def _slots(c):
    return dict(if_current=c.package, ae_current=c.current, ae_h30=c.h30)


def _reject(c, slots):
    with pytest.raises(ValueError, match='^FIXED_REVIEW_MISMATCH$') as error:
        review_fixed_predictions(c.raw, c.prepared, slots)
    assert error.value.__suppress_context__


def test_supported_results_preserve_predeclared_roster(demo):
    from traffic_anomaly.release_if_evaluation import evaluate_release_if_result

    slots = _slots(demo)
    r = review_fixed_predictions(demo.raw, demo.prepared, dict(reversed(slots.items())))
    assert r == review_fixed_predictions(demo.raw, demo.prepared, slots)
    assert list(r['methods']) == ['if_current', 'ae_current', 'ae_h15', 'ae_h30', 'ae_capacity']
    assert r['gate'] == 'BLOCKED' and r['execution_permitted'] is False
    assert r['model_execution'] == r['source_authentication'] == 'NOT_AUTHENTICATED'
    assert r['status'] == 'INCOMPLETE_ROSTER' and r['model_common_valid_minutes'] is None
    assert r['training_count'] == 6 and r['calibration_count'] == 5
    assert r['input_common_minutes'] == 33 and r['input_test_minutes'] == 16
    assert r['if_template_minimum'] == 32 and r['if_template_met'] is False
    assert r['missing_methods'] == ['ae_h15', 'ae_capacity']
    for key in r['missing_methods']:
        assert r['methods'][key] == dict(status='UNSUPPORTED_V1', policies=None, result_identity=None)
    old = json.loads(evaluate_release_if_result(demo.package, demo.pair))
    assert r['methods']['if_current']['policies'] == old['policies']
    for key, package in slots.items():
        entry = r['methods'][key]
        assert entry['result_identity']['manifest_sha256'] == package.identity.manifest_sha256
        for policy, row in entry['policies'].items():
            for field in ('scored_by_kind', 'unscored_by_kind', 'calendar_by_kind'):
                assert row[field] == old['policies'][policy][field]
    assert r['methods']['ae_h30']['policies']['P_U']['scored_by_kind'] == dict(normal=6, attack=7, unknown=3)
    s = json.dumps(r, allow_nan=False)
    assert len(s) < 32768 and all(k not in s for k in ('timestamps', '2026-01-', 'scores', 'training_losses'))


@pytest.mark.parametrize('state', ['FAILED', 'TIMEOUT', 'NOT_RUN', 'RESOURCE_LIMIT'])
def test_no_imputation_or_successful_subset_as_complete(demo, state):
    slots = _slots(demo)
    slots['ae_current'] = state
    r = review_fixed_predictions(demo.raw, demo.prepared, slots)
    assert r['model_common_valid_minutes'] is None
    assert r['methods']['ae_current'] == dict(status=state, policies=None, result_identity=None)
    assert r['missing_methods'] == ['ae_current', 'ae_h15', 'ae_capacity']
    assert r['methods']['if_current']['status'] == 'VERIFIED'
    assert r['methods']['ae_h30']['status'] == 'VERIFIED'


def test_no_available_score_preserves_input_supply(demo):
    slots = dict.fromkeys(_slots(demo), 'NOT_RUN')
    r = review_fixed_predictions(demo.raw, demo.prepared, slots)
    assert r['model_common_valid_minutes'] is None and r['input_test_minutes'] == 16
    assert len(r['missing_methods']) == 5
    assert all(x['policies'] is None for x in r['methods'].values())


@pytest.mark.parametrize('local,kind,missing', [
    (8, ('attack',) * 3, []),
    (9, ('attack',) * 3, ['validation_normal']),
    (15, ('unknown', 'normal', 'attack'), ['validation_normal']),
])
def test_missing_validation_history_reaches_fixed_review(local, kind, missing):
    from tests.core.release_input_cases import make_config, make_upstream
    from traffic_anomaly.release_inputs import prepare_release_inputs

    # The ten validation targets (30..39) are all normal. For the last target,
    # minute 8 is outside its 30-minute past, while minute 9 is still inside.
    raw = make_upstream(lengths=(40,) * 4, label_overrides={40 + local: kind, 150: ('attack',) * 3})
    prepared = prepare_release_inputs(raw, make_config())
    slots = dict.fromkeys(('if_current', 'ae_current', 'ae_h30'), 'NOT_RUN')
    report = review_fixed_predictions(raw, prepared, slots)
    assert report['input_common_minutes'] == 40 and report['input_test_minutes'] == 10
    assert report['missing_supply'] == missing
    assert report['gate'] == 'BLOCKED' and report['execution_permitted'] is False
    assert report['model_common_valid_minutes'] is None


@pytest.mark.parametrize('value', [None, True, 1, 'UNSUPPORTED_V1', 'VERIFIED', 'FAILED / detail', {}])
def test_cannot_spoof_status_or_smuggle_text(demo, value):
    _reject(demo, dict(_slots(demo), ae_current=value))


def test_roster_and_package_mismatch(demo):
    slots = _slots(demo)
    _reject(demo, {})
    _reject(demo, dict(slots, ae_h15=demo.h30))
    _reject(demo, dict(slots, ae_capacity=demo.current))
    _reject(demo, dict(slots, ae_h30=demo.current))
    _reject(demo, dict(slots, ae_current=demo.h30))
    _reject(demo, dict(slots, if_current=demo.current))
    _reject(demo, dict(slots, ae_current=replace(demo.current, identity=demo.h30.identity)))
    _reject(demo, dict(slots, if_current=sealed_evaluation_case().package))
    _reject(demo, None)


def test_no_model_call_and_no_mutation(demo, monkeypatch):
    from traffic_anomaly import release_autoencoder, release_iforest, release_inputs
    def forbid(*a, **kw):
        pytest.fail('unexpected model or fit')
    for module, name in ((release_iforest, '_compute'), (release_inputs, 'prepare_release_inputs')):
        monkeypatch.setattr(module, name, forbid)
    monkeypatch.setattr(release_autoencoder, 'fit_release_autoencoder', forbid)
    slots = _slots(demo)
    expected = slots.copy()
    review_fixed_predictions(demo.raw, demo.prepared, slots)
    assert slots == expected


def test_if_must_be_the_baseline_view_even_on_same_bound_inputs():
    case = sealed_evaluation_case(view='h30_26')
    _reject(case, dict(if_current=case.package, ae_current='NOT_RUN', ae_h30='NOT_RUN'))


@pytest.mark.parametrize('scenario', ['no_test', 'all_unknown', 'no_normal', 'no_attack', 'no_positive'])
def test_degenerate_inputs_keep_original_reasons(scenario):
    from traffic_anomaly.release_if_evaluation import evaluate_release_if_result

    case = sealed_evaluation_case(scenario=scenario)
    report = review_fixed_predictions(case.raw, case.prepared,
        dict(if_current=case.package, ae_current='NOT_RUN', ae_h30='TIMEOUT'))
    policies = report['methods']['if_current']['policies']
    assert policies == json.loads(evaluate_release_if_result(case.package, case.pair))['policies']
    assert all(v['undefined_reasons'] for v in policies.values())
    assert report['model_common_valid_minutes'] is None
    if scenario == 'no_test':
        assert report['input_test_minutes'] == 0
        assert all(v['calendar_test_minutes'] == 0 for v in policies.values())
    if scenario == 'all_unknown':
        assert all(v['scored_by_kind']['unknown'] == report['input_test_minutes'] for v in policies.values())
        assert report['input_test_minutes'] > 0
        assert all(v['metrics']['fpr'] is v['metrics']['fnr'] is None for v in policies.values())
