"""Distinct synthetic markers expose which rows reached the fit reduction."""
from math import fsum, log1p, sqrt

import numpy as np
import pytest

from tests.core.release_input_cases import make_config, make_upstream
from traffic_anomaly import release_inputs


@pytest.mark.parametrize('minute', [0, 17, 29, 30, 47, 48, 87, 88, 127, 128, 175])
def test_only_post_warmup_training_values_reach_statistics(monkeypatch, minute):
    # Warm-up [0,30), train [30,48), validation [48,88), calibration
    # [88,128) and test [128,176). Keep valid timing and labels fixed.
    base = make_upstream()
    config = make_config()
    original = release_inputs.prepare_release_inputs(base, config)
    row = base.minutes.values[minute]
    marked = make_upstream(value_overrides={minute: (row[0], float(100 + minute), *row[2:])})
    traces = []
    actual = release_inputs._fit_statistics

    def observe(z):
        traces.append(z.copy())
        return actual(z)

    monkeypatch.setattr(release_inputs, '_fit_statistics', observe)
    saved = release_inputs.prepare_release_inputs(marked, config)
    expected = marked.minutes.values[30:48]
    assert len(traces) == 1
    np.testing.assert_array_equal(traces[0], np.log1p(np.asarray(expected)))
    assert saved.labels.fit_indices == tuple(range(30, 48))
    state = saved.preprocessing
    assert state.fit_mask_sha256 == original.preprocessing.fit_mask_sha256
    selected = 30 <= minute < 48
    assert (state.fit_rows_sha256 != original.preprocessing.fit_rows_sha256) == selected
    assert (state.mean != original.preprocessing.mean) == selected
    assert (state.scale != original.preprocessing.scale) == selected
    # Independent scalar reference for the marked column, population variance.
    values = [log1p(item[1]) for item in expected]
    mean = fsum(values) / 18
    scale = sqrt(fsum((value - mean) ** 2 for value in values) / 18)
    assert state.mean[1] == pytest.approx(mean, rel=1e-12, abs=1e-12)
    assert state.scale[1] == pytest.approx(scale, rel=1e-12, abs=1e-12)
