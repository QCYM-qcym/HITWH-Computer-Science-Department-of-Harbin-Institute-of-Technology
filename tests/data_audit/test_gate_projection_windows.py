"""Synthetic window witnesses. A history input is not an additional v1 model."""
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from tests.core import release_input_reference as scalar
from tests.core.release_input_cases import make_config
from tests.data_audit.fixed_cases import fixed_case
from tests.data_audit.trial_cases import artificial_minutes
from tools.data_audit.gate_trial_statistics import verify_fixed_views, verify_statistics
from traffic_anomaly import release_inputs as inputs, release_minute_contract as codec


@pytest.fixture(scope='module')
def trial():
    raw = artificial_minutes(Path.cwd())[2]
    return raw, inputs.prepare_release_inputs(raw, make_config())


def _cells(common, a, b):
    return {(i, j) for i, ok in enumerate(common) if ok
            for j in range(13) if a[i][j] != b[i][j]}


def _differences(prepared, counts):
    m = prepared.minutes
    assert tuple(sum(h.valid) for h in m.histories) == counts
    for h, window in zip(m.histories, (15, 30), strict=True):
        # Independent scalar median/MAD oracle over [i-window, i), including
        # its own segmentation and warm-up. No saved predictions enter it.
        ref = scalar._history(m.current_values, m.prepared_valid, m.timestamps,
                              m.segment_ordinals, window, 1e-6)
        assert h.window == window and h.valid == ref['valid']
        assert h.residual == ref['residual']
    short, long = m.histories
    assert m.common_valid == long.valid
    cells = _cells(m.common_valid, short.residual, long.residual)
    # Locate changed coordinates in original calendar space, not packed rows.
    axis = np.flatnonzero(m.common_valid)
    x, y = (np.asarray(h.residual, dtype=np.float32)[axis] for h in m.histories)
    assert x.shape == y.shape == (counts[1], 13)
    assert np.isfinite(x).all() and np.isfinite(y).all()
    assert cells == {(int(axis[i]), int(j)) for i, j in np.argwhere(x != y)}
    return cells


def _changed(base, edited, slot):
    return _cells(base.minutes.common_valid, base.minutes.histories[slot].residual,
                  edited.minutes.histories[slot].residual)


def _reject_other_fixture(raw, prepared):
    for check in (verify_statistics, verify_fixed_views):
        with pytest.raises(ValueError, match='^ARTIFICIAL_STATISTICS_MISMATCH$'):
            check(raw, prepared)


def test_periodic_fixture_alone_cannot_detect_a_history_swap(trial):
    raw, base = trial
    assert verify_statistics(raw, base) is None
    assert verify_fixed_views(raw, base) is None
    assert len(base.minutes.timestamps) == 176
    assert _differences(base, (116, 56)) == set()


@pytest.mark.parametrize('indices,expected', [
    ((174,), {(175, 1)}),
    (range(128, 134), set()),
    (range(128, 135), {(158, 1)}),
], ids=['previous-minute', 'older-six', 'older-seven'])
def test_perturbations_in_test_segment_separate_the_windows(trial, indices, expected):
    raw, base = trial
    rows = list(raw.minutes.values)
    assert rows[174][1] == 2.
    for i in indices:
        rows[i] = (rows[i][0], 3. if i == 174 else 2048., *rows[i][2:])
    edited = replace(raw.minutes, values=tuple(rows))
    changed = codec.decode_release_minute_package(dict(
        codec.encode_release_minute_package(edited, raw.segments)))
    prepared = inputs.prepare_release_inputs(changed, make_config())
    assert prepared.preprocessing == base.preprocessing
    assert prepared.minutes.common_valid == base.minutes.common_valid
    assert changed.identity != raw.identity
    _reject_other_fixture(changed, prepared)
    assert _differences(prepared, (116, 56)) == expected

    if 174 in indices:
        # The change at 174 first enters history at 175. Its H15 median
        # now equals the current value, whereas H30 is unchanged there.
        assert _changed(base, prepared, 0) == {(174, 1), (175, 1)}
        assert _changed(base, prepared, 1) == {(174, 1)}
        assert prepared.minutes.histories[0].residual[175][1] == 0.
    else:
        # At 158 H30 covers [128,158), H15 only [143,158). No altered
        # minute is itself a common endpoint in this variant.
        assert _changed(base, prepared, 0) == set()
        assert _changed(base, prepared, 1) == expected


def test_multiday_fixture_distinguishes_windows_only_in_training():
    case = fixed_case()
    assert len(case.pair.roles) == 185
    cells = _differences(case.prepared, (108, 33))
    assert cells == {(i, j) for i in range(37, 41) for j in range(6)}
    assert all(case.pair.roles[i] == 'train' for i, _ in cells)
    _reject_other_fixture(case.raw, case.prepared)
