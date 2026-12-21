"""Third-party cross-check of the fixed example through numeric admission only."""
from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from tests.core.release_input_cases import make_config
from tests.data_audit.trial_cases import artificial_minutes
from tools.data_audit import gate_trial_statistics
from traffic_anomaly import release_autoencoder, release_iforest, release_inputs, release_model_inputs


def test_fixed_matrices_against_external_scaler_and_mad():
    from scipy.stats import median_abs_deviation
    from sklearn.preprocessing import StandardScaler

    _, _, raw = artificial_minutes(Path.cwd())
    prepared = release_inputs.prepare_release_inputs(raw, make_config())
    pair = release_model_inputs.pair_release_model_inputs(raw, prepared)
    common = np.r_[30:48, 78:88, 118:128, 158:176]
    logged = np.log1p(np.asarray(raw.minutes.values))
    scaler = StandardScaler().fit(logged[30:48])
    scaled = scaler.transform(logged)
    # The project centers truly constant columns on the observed value,
    # avoiding numerical noise from averaging a repeated nonzero constant.
    constant = np.ptp(logged[30:48], axis=0) == 0
    assert constant.sum() == 5 and np.all(scaler.scale_[constant] == 1)
    scaled[:, constant] = logged[:, constant] - logged[30, constant]
    current = scaled[common].astype(np.float32)
    expected = {'current13': current}
    for width, joined in ((15, pair.joined_h15), (30, pair.joined_h30)):
        # Segment-local by construction: the first endpoint in each segment
        # has 30 predecessors. The rightmost (current) sample is not history.
        windows = sliding_window_view(scaled, width + 1, axis=0)[common - width]
        past = windows[..., :-1]
        center = np.median(past, axis=-1)
        mad = median_abs_deviation(past, axis=-1, scale=1.0, nan_policy='raise')
        residual = (scaled[common] - center) / (mad + 1e-6)
        target = np.column_stack((current, residual.astype(np.float32)))
        actual = np.asarray([joined[i] for i in common], dtype=np.float32)
        np.testing.assert_array_equal(actual, target, strict=True)
        if width == 30:
            expected['h30_26'] = target

    # H15 is only a proposed input view. No estimator, torch or score here.
    unused = np.ones(176, dtype=bool)
    unused[common] = False
    for admit in (release_iforest._validated_inputs, release_autoencoder._admit):
        for view, target in expected.items():
            values = admit(pair, view)
            assert values.common_indices == tuple(common)
            assert values.train_indices == tuple(range(30, 48))
            assert values.calibration_indices == tuple(range(118, 128))
            assert not values.matrix.flags.writeable
            assert np.isnan(values.matrix[unused]).all()
            np.testing.assert_array_equal(values.matrix[common], target, strict=True)
    assert gate_trial_statistics.verify_fixed_views(raw, prepared) is None
