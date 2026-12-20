"""Hand reconstruction arithmetic on the 185-minute artificial input only.

The fixed fixture supplies a paired calendar. Its invented saved predictions
are not used. No network, weights, optimizer, capacity profile or additional
v1 package is created. This checks channel arithmetic, not model execution.
"""
import numpy as np
import pytest

from tests.data_audit.fixed_cases import fixed_case
from traffic_anomaly.candidate_autoencoder import _calibrate, _reconstruction_scores
from traffic_anomaly.release_if_evaluation import _policy_report


@pytest.fixture(scope='module')
def pair():
    return fixed_case().pair


@pytest.mark.parametrize('window,history_mse,tied_q99,linear_q99', [
    (None, None, 9., 15.72),
    (15, 1., 5., 8.36),
    (30, 4., 6.5, 9.86),
])
@pytest.mark.parametrize('tail', [3, 4], ids=['ties', 'interpolation'])
def test_hand_reconstruction_and_fixed_alarms(pair, window, history_mse, tied_q99, linear_q99, tail):
    import torch

    minutes = pair.prepared_minutes
    common = np.asarray(minutes.common_valid)
    calendar = np.asarray(pair.roles) == 'test'
    assert common.shape == (185,) and common.sum() == 33
    assert minutes.histories[0].valid[122] and not common[122]  # H15 alone cannot score
    assert tuple(np.flatnonzero(common & calendar)) == (*range(137, 147), *range(177, 183))
    assert pair.population.calibration_indices == tuple(range(102, 107))
    assert pair.joined_h15[37] != pair.joined_h30[37]
    rows = {None: minutes.current_values, 15: pair.joined_h15, 30: pair.joined_h30}[window]
    x = np.asarray(rows, dtype=np.float32)[common]
    assert x.shape == (33, 13 if window is None else 26)

    # For two exact zero coordinates in each 13-wide block, set the invented
    # reconstruction to (2d, 3d). All other coordinates reconstruct exactly.
    # The mean square is (4 + 9) d² / 13 = d² with no float32 addition error.
    fired = [137, 141, 143, 144, 146, 178, 180]
    d = np.full(185, 3)
    d[71] = 10  # validation outlier must not enter calibration
    d[102:107] = (0, 1, 2, 3, tail)
    d[fired] = 4
    assert not x[:, 11:13].any()
    output = x.copy()
    output[:, 11:13] = d[common, None] * (2, 3)
    if window:
        assert not x[:, 24:26].any()
        output[:, 24:26] = (2, 3) if window == 15 else (4, 6)
        # The first residual separates the two histories at training minute
        # 37. Zero that coordinate to detect an accidental H15/H30 swap.
        probe = np.flatnonzero(common).tolist().index(37)
        residual = float(x[probe, 13])
        assert (0 < residual < 1) if window == 15 else (residual > 1_000_000)
        output[probe, 13] = 0.

    class FixedOutput:
        def eval(self):
            return self

        def __call__(self, tensor):
            assert torch.is_inference_mode_enabled()
            np.testing.assert_array_equal(tensor.numpy(), x)
            return torch.from_numpy(output)

    method = 'current_ae' if window is None else 'history_ae'
    combined, current, history = _reconstruction_scores(FixedOutput(), x, method)
    expected = d[common] ** 2
    np.testing.assert_array_equal(current, expected)
    if window is None:
        assert np.isnan(history).all()
    else:
        history_expected = np.full(33, history_mse)
        history_expected[probe] = (13 * history_mse + residual * residual) / 13
        np.testing.assert_array_equal(history, history_expected)
        expected = (expected + history_expected) / 2
    np.testing.assert_array_equal(combined, expected)

    scores = np.full(185, np.nan)
    scores[common] = combined
    threshold, alarms, meta = _calibrate(scores, common, np.asarray(pair.population.calibration_mask))
    # Q99 interpolates 96% from the fourth to the fifth sorted value.
    assert threshold == pytest.approx(tied_q99 if tail == 3 else linear_q99, abs=2e-15, rel=0)
    assert (meta['equal_count'], meta['strictly_above_count']) == ((2, 0) if tail == 3 else (0, 1))
    if tail == 3:
        assert scores[138] == threshold and not alarms[138]
    assert list(np.flatnonzero(alarms & calendar)) == fired
    assert np.isnan(scores[~common]).all() and not alarms[~common].any()

    # Hand labels for the 16 scored test minutes: AAAANNTMNAANNATN.
    # T is Attempted alone, M is Attempted plus an explicit attack. Both
    # 143 (T) and 144 (M) alarm but neither enters P_U's confusion matrix.
    for column, (normal, attack, unknown, fp, fn) in enumerate((
        (6, 7, 3, 2, 4),   # P_U
        (8, 8, 0, 3, 4),   # P_B
        (6, 10, 0, 2, 5),  # P_A
    )):
        labels = np.asarray(pair.labels.saved.label_kinds)[:, column]
        result = _policy_report(labels == 'normal', labels == 'attack', calendar & common,
                                alarms, calendar, common, calendar & ~common)
        assert result['calendar_test_minutes'] == 78 and result['excluded_unscored_test_minutes'] == 62
        assert result['scored_by_kind'] == dict(normal=normal, attack=attack, unknown=unknown)
        assert result['confusion_counts'] == dict(fp=fp, fn=fn, tn=normal - fp, tp=attack - fn)
        assert result['metrics']['fpr'] == fp / normal and result['metrics']['fnr'] == fn / attack
