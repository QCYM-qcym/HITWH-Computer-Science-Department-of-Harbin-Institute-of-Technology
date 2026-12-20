"""Only the registered artificial fixture may pass the independent fit check."""
from dataclasses import replace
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
    with pytest.raises(ValueError, match='^ARTIFICIAL_STATISTICS_MISMATCH$') as caught:
        stats.verify_statistics(raw, prepared)
    assert caught.value.__suppress_context__


def _reseal(prepared, **changes):
    state = replace(prepared.preprocessing, **changes)
    return inputs._snapshot(prepared.context, state, prepared.minutes, prepared.labels)


def _change(row, col, value):
    return row[:col] + (value,) + row[col+1:]


def test_declared_fit_matches_standard_scaler_on_the_training_slice_only(case):
    import numpy as np
    from sklearn.preprocessing import StandardScaler

    raw, prepared = case
    # The external implementation is a test oracle only. The artificial
    # checker in tools remains independent of the model dependencies.
    values = np.log1p(np.asarray(raw.minutes.values[30:48], dtype=np.float64))
    reference = StandardScaler().fit(values)
    assert reference.n_samples_seen_ == 18 and reference.n_features_in_ == 13
    assert np.count_nonzero(reference.var_ == 0) == 5
    np.testing.assert_allclose(prepared.preprocessing.mean, reference.mean_, rtol=1e-12, atol=1e-12)
    np.testing.assert_allclose(prepared.preprocessing.scale, reference.scale_, rtol=1e-12, atol=1e-12)


def test_new_and_reloaded_fit_without_using_numpy_reduction(case, monkeypatch):
    raw, prepared = case
    restored = inputs.decode_release_input_package(dict(inputs.encode_release_input_package(prepared)))
    assert prepared.labels.fit_indices == tuple(range(30, 48))

    def forbidden(*args):
        pytest.fail('must not rerun the producer to check its own parameters')

    for name in ('prepare_release_inputs', '_fit_state', '_fit_statistics'):
        monkeypatch.setattr(inputs, name, forbidden)
    for item in (prepared, restored):
        assert stats.verify_statistics(raw, item) is None


@pytest.mark.parametrize('field', ['mean', 'scale'])
@pytest.mark.parametrize('col', range(13))
def test_every_fitted_parameter_is_checked_after_resealing(case, field, col):
    raw, prepared = case
    values = getattr(prepared.preprocessing, field)
    changed = _reseal(prepared, **{field: _change(values, col, values[col]+1e-7)})
    inputs.encode_release_input_package(changed)
    _reject(raw, changed)


def test_scale_one_is_exact_for_constant_column(case):
    raw, prepared = case
    state = prepared.preprocessing
    assert state.scale[0] == 1.
    _reject(raw, _reseal(prepared, scale=_change(state.scale, 0, math.nextafter(1., 2.))))
    # A one-ULP drift in a nonconstant reduction is not a portability failure.
    altered = _reseal(prepared, scale=_change(state.scale, 1, math.nextafter(state.scale[1], 2.)))
    assert stats.verify_statistics(raw, altered) is None


@pytest.mark.parametrize('bad', [True, 1, math.inf, -math.inf, math.nan, 0., -1.])
def test_bad_scale_and_nonfinite_values_do_not_pass(case, bad):
    raw, prepared = case
    state = prepared.preprocessing
    invalid = replace(state, scale=_change(state.scale, 0, bad))
    _reject(raw, replace(prepared, preprocessing=invalid))


@pytest.mark.parametrize('name, value', [
    ('n_samples_seen', 18.), ('n_samples_seen', 17), ('fit_window', 30.),
    ('fit_mask_sha256', '0'*64), ('audit_fit_policy', 'P_B'),
])
def test_strict_fit_declaration(case, name, value):
    raw, prepared = case
    invalid = replace(prepared.preprocessing, **{name: value})
    _reject(raw, replace(prepared, preprocessing=invalid))


def test_warmup_has_the_same_values_but_fit_row_digest_must_bind_the_indices(case):
    raw, prepared = case
    assert raw.minutes.values[:18] == raw.minutes.values[30:48]
    wrong = inputs._rows_sha(raw.minutes, tuple(range(18)))
    assert wrong != prepared.preprocessing.fit_rows_sha256
    _reject(raw, _reseal(prepared, fit_rows_sha256=wrong))


@pytest.mark.parametrize('policy, epsilon', [('P_B', 1e-6), ('P_U', 1e-5)])
def test_other_valid_configuration_cannot_claim_fixed_recipe(case, policy, epsilon):
    raw, prepared = case
    other = inputs.prepare_release_inputs(raw, make_config(policy=policy, epsilon=epsilon))
    assert other.preprocessing.mean == prepared.preprocessing.mean
    _reject(raw, other)


def test_matching_length_and_fitting_indices_are_insufficient(case):
    raw, prepared = case
    other = make_upstream()
    candidate = inputs.prepare_release_inputs(other, prepared.context.configuration)
    assert candidate.labels.fit_indices == prepared.labels.fit_indices
    _reject(other, candidate)
    _reject(replace(other, identity=raw.identity), prepared)
    _reject(raw, candidate)
    _reject(None, prepared)
    _reject(raw, None)


def test_even_consistent_producer_and_replay_can_select_the_wrong_rows(case, monkeypatch):
    raw, prepared = case
    mask = (True,) * 18 + (False,) * 158
    monkeypatch.setattr(inputs, '_fit_selection', lambda *args: mask)
    wrong = inputs.prepare_release_inputs(raw, make_config())
    assert wrong.labels.fit_indices == tuple(range(18))
    assert wrong.preprocessing.mean == prepared.preprocessing.mean
    assert wrong.preprocessing.scale == prepared.preprocessing.scale
    assert inputs.verify_release_input_derivation(raw, wrong).status == 'MATCHED'
    _reject(raw, wrong)


def test_unrelated_recipe_is_refused_before_its_contents_are_encoded(monkeypatch):
    other = make_upstream()
    candidate = inputs.prepare_release_inputs(other, make_config())

    def forbidden(*args):
        pytest.fail('unregistered recipe should not enter numerical or encoding work')

    monkeypatch.setattr(inputs, 'encode_release_minute_package', forbidden)
    _reject(other, candidate)
