"""Numerical projection of the artificial common views, without any estimator."""
from dataclasses import replace
from fractions import Fraction
import math
from pathlib import Path

import pytest

from tests.core.release_input_cases import make_config, make_upstream
from tests.data_audit.trial_cases import artificial_minutes
from tools.data_audit import gate_trial_statistics as stats
from traffic_anomaly import release_inputs as inputs


@pytest.fixture(scope='module')
def case():
    _, _, raw = artificial_minutes(Path.cwd())
    return raw, inputs.prepare_release_inputs(raw, make_config())


def _reject(raw, prepared):
    with pytest.raises(ValueError, match='^ARTIFICIAL_STATISTICS_MISMATCH$') as error:
        stats.verify_fixed_views(raw, prepared)
    assert error.value.__suppress_context__


def _change(items, i, value):
    return items[:i] + (value,) + items[i+1:]


def _alter(prepared, window, index, value, column=0):
    axis = prepared.minutes
    if window == 0:
        rows = axis.current_values
        rows = _change(rows, index, _change(rows[index], column, value))
        axis = replace(axis, current_values=rows)
    else:
        slot = (15, 30).index(window)
        history = axis.histories[slot]
        rows = history.residual
        rows = _change(rows, index, _change(rows[index], column, value))
        axis = replace(axis, histories=_change(axis.histories, slot, replace(history, residual=rows)))
    return inputs._snapshot(prepared.context, prepared.preprocessing, axis, prepared.labels)


def test_fresh_and_restored_without_reusing_producer_arithmetic(case, monkeypatch):
    raw, saved = case
    restored = inputs.decode_release_input_package(dict(inputs.encode_release_input_package(saved)))

    def forbidden(*_args, **_kwargs):
        pytest.fail('no production transforms, history or fitted reductions')

    for name in ('_transform', '_fit_statistics', '_fit_state', '_history', 'prepare_release_inputs'):
        monkeypatch.setattr(inputs, name, forbidden)
    for item in (saved, restored):
        assert stats.verify_fixed_views(raw, item) is None


@pytest.mark.parametrize('window', [0, 15, 30])
@pytest.mark.parametrize('index', [30, 47, 78, 87, 118, 127, 158, 175])
def test_one_tolerated_binary64_drift_changes_a_projected_cell(case, window, index):
    raw, saved = case
    altered = _alter(saved, window, index, 5e-13)
    assert inputs.verify_release_input_derivation(raw, altered).status == 'MATCHED'
    assert stats.verify_statistics(raw, altered) is None
    _reject(raw, altered)


@pytest.mark.parametrize('window', [0, 15, 30])
@pytest.mark.parametrize('value', [-0., 2.**-151, -(2.**-150)])
def test_numerical_equality_includes_signed_zero_and_zero_rounding(case, window, value):
    raw, saved = case
    assert stats.verify_fixed_views(raw, _alter(saved, window, 30, value)) is None


@pytest.mark.parametrize('window', [0, 15, 30])
def test_first_value_above_the_zero_rounding_boundary_is_detected(case, window):
    raw, saved = case
    # Half the smallest positive binary32 subnormal rounds to even (zero).
    half = 2.**-150
    assert stats.verify_fixed_views(raw, _alter(saved, window, 78, half)) is None
    changed = _alter(saved, window, 78, math.nextafter(half, math.inf))
    assert inputs.verify_release_input_derivation(raw, changed).status == 'MATCHED'
    _reject(raw, changed)


def test_binary32_half_steps_round_to_even_in_both_directions():
    step = Fraction(1, 2**23)
    for bit in (0, 1):
        middle = 1 + (bit + Fraction(1, 2))*step
        expected = 1 + round(bit + Fraction(1, 2))*step
        for sign in (-1, 1):
            assert stats._project(float(sign*middle)) == sign*expected
        assert stats._project(math.nextafter(float(middle), 0.)) == 1 + bit*step
        assert stats._project(math.nextafter(float(middle), 2.)) == 1 + (bit+1)*step


@pytest.mark.parametrize('window', [0, 15, 30])
def test_only_common_values_are_compared_in_this_layer(case, window):
    raw, saved = case
    # current and short history exist at 29, but this is not a common endpoint.
    if window != 30:
        assert stats.verify_fixed_views(raw, _alter(saved, window, 29, 5e-13)) is None
    # All three views have a final column. A projected overflow must fail safely.
    _reject(raw, _alter(saved, window, 175, 1e100, column=12))


def test_independent_state_is_used_for_the_projection(case):
    raw, saved = case
    # A tiny change in the fitted mean and matching transformed rows passes
    # both the original state tolerance and its saved-parameter replay.
    state = saved.preprocessing
    mean = _change(state.mean, 0, state.mean[0]+5e-13)
    values = tuple(_change(row, 0, -5e-13) for row in saved.minutes.current_values)
    altered = inputs._snapshot(saved.context, replace(state, mean=mean),
                               replace(saved.minutes, current_values=values), saved.labels)
    assert inputs.verify_release_input_derivation(raw, altered).status == 'MATCHED'
    assert stats.verify_statistics(raw, altered) is None
    _reject(raw, altered)


def test_missing_common_endpoint_even_after_rebinding_qualifications(case):
    raw, saved = case
    axis = saved.minutes
    short, long = axis.histories
    long = replace(long, valid=_change(long.valid, 175, False),
                   invalid_reason=_change(long.invalid_reason, 175, 'nonfinite_history'),
                   residual=_change(long.residual, 175, (None,)*13))
    axis = replace(axis, histories=(short, long), common_valid=_change(axis.common_valid, 175, False))
    masks = inputs._qualifications(saved.context, axis, saved.labels.label_kinds)
    altered = inputs._snapshot(saved.context, saved.preprocessing, axis,
                               replace(saved.labels, qualification_masks=masks))
    assert stats.verify_statistics(raw, altered) is None
    _reject(raw, altered)


def test_preserves_statistics_binding_and_shape_checks(case):
    raw, saved = case
    other = make_upstream()
    _reject(other, inputs.prepare_release_inputs(other, make_config()))
    _reject(raw, replace(saved, minutes=replace(saved.minutes, histories=saved.minutes.histories[::-1])))
    for value in (math.nan, math.inf, True):
        rows = saved.minutes.current_values
        invalid = _change(rows, 30, _change(rows[30], 0, value))
        _reject(raw, replace(saved, minutes=replace(saved.minutes, current_values=invalid)))
    _reject(None, saved)
