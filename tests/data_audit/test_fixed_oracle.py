"""Independent tests of invented, fixed predictions. No estimator is invoked."""
import numpy as np
import pytest


@pytest.fixture(scope='module')
def case():
    from tests.data_audit.fixed_cases import fixed_case

    return fixed_case()


def test_saved_ae_predictions_are_separate_and_ties_do_not_alarm(case):
    for packet, view, cal, threshold in (
        (case.current, 'current13', [1., 2., 3., 4., 4.], 4.),
        (case.h30, 'h30_26', [1., 3., 8., 8., 8.], 8.),
    ):
        r = packet.result
        assert r.view == view and r.scored_mask == case.package.result.scored_mask
        assert [r.scores[i] for i in r.calibration_indices] == cal
        assert np.quantile(cal, .99, method='linear') == r.threshold == threshold
        assert r.calibration.equal_count == cal.count(threshold)
        assert r.calibration.strictly_above_count == 0
        assert [r.predictions[i] for i in r.calibration_indices] == [False] * 5
        assert all(r.predictions[i] is False for i in range(185) if r.scores[i] == threshold)
        assert r.raw_identity == case.raw.identity and r.prepared_identity == case.prepared.identity
    assert case.current.result.predictions != case.h30.result.predictions != case.package.result.predictions


def _slots(case):
    return dict(if_current=case.package, ae_current=case.current, ae_h30=case.h30)


@pytest.fixture(scope='module')
def reviewed(case):
    from tools.data_audit.gate_fixed import review_fixed_predictions

    return review_fixed_predictions(case.raw, case.prepared, _slots(case))


@pytest.mark.parametrize(('method', 'flags'), [
    ('if_current', '0100101001010010'),
    ('ae_current', '1001110101101000'),
    ('ae_h30', '0110001011001110'),
])
@pytest.mark.parametrize(('policy', 'attempted', 'mixed'), [
    ('P_U', '?', '?'), ('P_B', 'N', 'A'), ('P_A', 'A', 'A'),
])
def test_same_scored_minutes_and_sklearn_confusion(case, reviewed, method, flags, policy, attempted, mixed):
    from sklearn.metrics import confusion_matrix

    # 16 common scored test minutes, in order (three on day one, thirteen
    # on day two). T is Attempted only. M includes a definite attack as well.
    population = tuple(range(137, 147)) + tuple(range(177, 183))
    truth = 'AAAANNTMNAANNATN'.replace('T', attempted).replace('M', mixed)
    result = _slots(case)[method].result
    assert tuple(i for i in range(107, 185) if result.scored_mask[i]) == population
    assert all(result.predictions[i] is (flag == '1') for i, flag in zip(population, flags, strict=True))

    entry = reviewed['methods'][method]
    assert entry['status'] == 'VERIFIED'
    detail = entry['policies'][policy]
    assert detail['calendar_test_minutes'] == 78
    assert detail['scored_test_minutes'] == 16
    assert detail['excluded_unscored_test_minutes'] == 62
    assert detail['unscored_by_kind'] == dict(normal=57, attack=5, unknown=0)
    assert detail['scored_by_kind'] == dict(
        normal=truth.count('N'), attack=truth.count('A'), unknown=truth.count('?'))
    actual, predicted = zip(*[(int(kind == 'A'), int(alarm)) for kind, alarm in zip(truth, flags, strict=True)
                              if kind != '?'])
    tn, fp, fn, tp = confusion_matrix(actual, predicted, labels=[0, 1]).ravel().tolist()
    assert detail['confusion_counts'] == dict(tn=tn, fp=fp, fn=fn, tp=tp)
    assert detail['metrics'] == pytest.approx(dict(
        fpr=fp / (tn + fp), fnr=fn / (tp + fn), recall=tp / (tp + fn),
        precision=tp / (tp + fp), f1=2 * tp / (2 * tp + fp + fn)))
    assert detail['undefined_reasons'] == {}


@pytest.mark.parametrize('failure', ['NOT_RUN', 'FAILED', 'TIMEOUT', 'RESOURCE_LIMIT'])
def test_unavailable_slot_cannot_turn_into_normal_predictions(case, reviewed, failure):
    from tools.data_audit.gate_fixed import review_fixed_predictions

    slots = _slots(case)
    slots['ae_h30'] = failure
    changed = review_fixed_predictions(case.raw, case.prepared, slots)
    missing = changed['methods']['ae_h30']
    assert missing['status'] == failure and missing['policies'] is None
    for name in ('if_current', 'ae_current'):
        assert changed['methods'][name]['policies'] == reviewed['methods'][name]['policies']


def test_changed_epsilon_cannot_silently_replace_the_registered_review():
    from tests.data_audit.fixed_cases import fixed_case
    from tools.data_audit.gate_fixed import review_fixed_predictions

    altered = fixed_case(history_failure=True)
    assert altered.pair.population.train_indices == tuple(range(35, 40))
    assert altered.pair.population.preprocessing_fit_indices == tuple(range(35, 41))
    assert altered.current.result.scored_mask[40] is False
    assert altered.h30.result.scored_mask[40] is False
    with pytest.raises(ValueError, match='^FIXED_REVIEW_MISMATCH$'):
        review_fixed_predictions(altered.raw, altered.prepared, _slots(altered))
