"""Artificial saved predictions only. No estimator or external data."""
from dataclasses import replace
from hashlib import sha256
import json

import numpy as np
import pytest

from tests.core.release_if_evaluation_cases import sealed_evaluation_case
from traffic_anomaly import release_if_breakdown as breakdown
from traffic_anomaly.release_if_evaluation import ReleaseIFEvaluationError, evaluate_release_if_result
from traffic_anomaly.release_if_result_contract import make_release_if_result_package


@pytest.fixture(scope='module')
def mixed():
    return sealed_evaluation_case()


@pytest.mark.parametrize('view', ['current13', 'h30_26'])
def test_projection_preserves_sealed_minutes_and_binds_original(view):
    case = sealed_evaluation_case(view=view)
    base = evaluate_release_if_result(case.package, case.pair)
    raw = breakdown.evaluate_release_if_breakdown(case.package, case.pair)
    assert raw == breakdown.evaluate_release_if_breakdown(case.package, case.pair)
    assert raw.endswith(b'\n') and len(raw) <= breakdown.BREAKDOWN_BYTE_LIMIT
    report = json.loads(raw)
    assert report['evaluation_sha256'] == sha256(base).hexdigest()
    assert report['evaluation_byte_count'] == len(base)
    assert report['profile_id'] == 'c17-release-iforest-fixed-prediction-breakdown-v1'
    assert report['status'] == 'SAVED_PREDICTION_BREAKDOWN'
    assert report['attack_categories'] == 'NOT_AVAILABLE_IN_SAVED_INPUTS'
    for field, value in json.loads(base).items():
        if field not in ('profile_id', 'status', 'policies'):
            assert report[field] == value
    assert report['grouping'] == dict(feature='completed_source_record_count',
        quantile=0.9, method='linear', comparison='STRICT_GREATER', training_count=18, threshold=1.)
    assert report['calibration'] == dict(quantile=0.99, method='linear', sample_count=10,
        lower_rank=9, upper_rank=10, upper_weight=0.91, lower_score=0., upper_score=0.,
        threshold=0., equal_count=10, strictly_above_count=0)
    for policy, expected in json.loads(base)['policies'].items():
        section = report['policies'][policy]
        groups = section['overall']['normal_groups']
        assert section['overall'] == {**expected, 'normal_groups': groups}
        assert groups['high'] == dict(fp=0, n=0, fpr=None,
                                      undefined_reason='NO_SCORED_TEST_NORMAL_IN_GROUP')
        assert groups['ordinary'] == dict(fp=expected['confusion_counts']['fp'],
            n=expected['scored_by_kind']['normal'], fpr=expected['metrics']['fpr'], undefined_reason=None)
        assert section['days'] == [dict(section['overall'],
            day=case.pair.prepared_minutes.timestamps[-1].date().isoformat())]
    assert report['policies']['P_U']['episodes'] == dict(total=2, unscored=1,
        fully_scored=dict(total=1, detected=1, no_alarm=0),
        partly_scored=dict(total=0, detected=0, no_alarm=0))
    assert report['policies']['P_U']['overall']['confusion_counts']['fn'] == 1


def test_calibration_uses_saved_threshold_and_reports_interpolating_ranks(mixed):
    scores = list(mixed.result.scores)
    scores[mixed.result.calibration_indices[-1]] = 100.
    threshold = float(np.quantile([0.] * 9 + [100.], .99, method='linear'))
    predictions = tuple(None if score is None else score > threshold for score in scores)
    result = replace(mixed.result, scores=tuple(scores), threshold=threshold, predictions=predictions)
    package = make_release_if_result_package(mixed.pair, result)
    report = json.loads(breakdown.evaluate_release_if_breakdown(package, mixed.pair))
    assert report['calibration'] == dict(quantile=0.99, method='linear', sample_count=10,
        lower_rank=9, upper_rank=10, upper_weight=0.91, lower_score=0., upper_score=100.,
        threshold=threshold, equal_count=0, strictly_above_count=1)
    assert report['policies']['P_U']['episodes']['fully_scored']['no_alarm'] == 1


def test_count_quantile_preserves_integer_ties():
    # Binary 0.9 * 9 can interpolate to just under 2 and misclassify a tied minute.
    assert breakdown._count_q90([1] * 9 + [11]) == 2.
    assert breakdown._count_q90([42]) == 42.


def test_single_eligible_train_and_calibration_minute_and_invalid_gap(monkeypatch):
    from tests.core import release_input_cases

    make_upstream = release_input_cases.make_upstream

    def with_gaps(**options):
        # Only 47 and 127 retain all-normal history. A gap between two attacks
        # ends the first attack run and restarts warm-up for the second.
        options['label_overrides'].update({i: ('attack',) * 3 for i in (16, 96, 158, 160)})
        return make_upstream(invalid_indices=(159,), **options)

    monkeypatch.setattr(release_input_cases, 'make_upstream', with_gaps)
    case = sealed_evaluation_case(scenario='no_positive')
    report = json.loads(breakdown.evaluate_release_if_breakdown(case.package, case.pair))
    assert report['grouping']['training_count'] == report['grouping']['threshold'] == 1
    assert report['calibration'] == dict(quantile=.99, method='linear', sample_count=1,
        lower_rank=1, upper_rank=1, upper_weight=0., lower_score=0., upper_score=0.,
        threshold=0., equal_count=1, strictly_above_count=0)
    assert report['policies']['P_U']['episodes'] == dict(total=3, unscored=2,
        fully_scored=dict(total=1, detected=0, no_alarm=1),
        partly_scored=dict(total=0, detected=0, no_alarm=0))


def test_only_the_v1_verifier_rechecks_threshold(mixed, monkeypatch):
    from traffic_anomaly import release_if_result_contract, release_iforest, release_inputs

    checks = []
    calibrate = release_if_result_contract.calibrate

    def checked(scores):
        checks.append(tuple(scores))
        return calibrate(scores)

    def forbidden(*args, **kwargs):
        pytest.fail('projection called a producer')

    monkeypatch.setattr(release_if_result_contract, 'calibrate', checked)
    monkeypatch.setattr(release_iforest, 'fit_release_iforest', forbidden)
    for name in ('prepare_release_inputs', '_fit_state', '_transform', '_history'):
        monkeypatch.setattr(release_inputs, name, forbidden)
    breakdown.evaluate_release_if_breakdown(mixed.package, mixed.pair)
    assert checks == [(0.,) * 10]



@pytest.mark.parametrize('scenario', ['no_test', 'all_unknown', 'no_normal', 'no_attack'])
def test_absent_or_partly_scored_episodes(scenario):
    case = sealed_evaluation_case(scenario=scenario)
    section = json.loads(breakdown.evaluate_release_if_breakdown(case.package, case.pair))['policies']['P_U']
    episodes = section['episodes']
    if scenario == 'no_normal':
        assert episodes['partly_scored'] == dict(total=1, detected=1, no_alarm=0)
        assert episodes['total'] == 1 and episodes['unscored'] == 0
        assert section['overall']['confusion_counts']['fn'] == 14
    else:
        assert episodes['total'] == 0
    if scenario == 'no_test':
        assert section['days'] == []
    if scenario != 'no_attack':
        assert all(group['fpr'] is None for group in section['overall']['normal_groups'].values())


@pytest.mark.parametrize('index,changes', [
    (158, {0: 1.5, 5: 1.5}), (158, {0: 2.}), (158, {0: 2., 5: 2.}),
    (158, {5: 0.5, 6: 0.5}), (158, {12: 2.}), (30, {1: 2.}),
])
def test_forged_grouping_count_or_preprocessing_rows_rejected(mixed, index, changes):
    rows = list(mixed.pair.raw_values)
    rows[index] = tuple(changes.get(j, value) for j, value in enumerate(rows[index]))
    with pytest.raises(ReleaseIFEvaluationError, match='INVALID_EVALUATION_INPUT'):
        breakdown.evaluate_release_if_breakdown(mixed.package, replace(mixed.pair, raw_values=tuple(rows)))


def test_v1_rejection_precedes_projection_and_output_is_bounded(mixed, monkeypatch):
    with pytest.raises(ReleaseIFEvaluationError, match='INVALID_EVALUATION_ARGUMENTS'):
        breakdown.evaluate_release_if_breakdown(None, None)
    monkeypatch.setattr(breakdown, 'BREAKDOWN_BYTE_LIMIT', 1)
    with pytest.raises(ReleaseIFEvaluationError, match='RESOURCE_LIMIT'):
        breakdown.evaluate_release_if_breakdown(mixed.package, mixed.pair)
