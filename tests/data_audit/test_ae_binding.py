"""Artificial, hand-scored release packages. Never execute an estimator."""
from dataclasses import fields, replace
import builtins
import io

import pytest

from tools.data_audit import ae_binding
from traffic_anomaly import release_ae_result_contract as contract
from traffic_anomaly import release_autoencoder as ae
from traffic_anomaly import release_inputs


@pytest.fixture(scope='module')
def case():
    from tests.data_audit.fixed_cases import fixed_case
    return fixed_case()


def _reject(package, pair):
    with pytest.raises(ValueError, match='^AE_BINDING_MISMATCH$') as caught:
        ae_binding.verify_ae_binding(package, pair)
    assert type(caught.value) is ValueError and caught.value.__suppress_context__


def _declarations(package):
    cls = contract.ReleaseAEResultDeclarations
    return cls(**{f.name: getattr(package.context, f.name) for f in fields(cls)})


def _forbidden(*args, **kwargs):
    pytest.fail('unexpected model, preparation, I/O or operation order')


@pytest.mark.parametrize('slot', ['current', 'h30'])
def test_binding_checks_equivalent_decoded_identities_without_loading_or_replaying(case, slot, monkeypatch):
    saved = getattr(case, slot)
    package = contract.decode_release_ae_result_package(dict(contract.encode_release_ae_result_package(saved)))
    assert package.result.raw_identity == case.pair.raw_identity
    assert package.result.raw_identity is not case.pair.raw_identity
    assert package.load_report.input_pair_binding == 'NOT_PERFORMED'
    order = []

    def observe(module, name):
        original = getattr(module, name)

        def checked(*args):
            order.append(name)
            return original(*args)
        monkeypatch.setattr(module, name, checked)

    observe(contract, 'encode_release_ae_result_package')
    observe(ae, '_admit')
    observe(ae_binding.if_contract, '_bind')
    for key in ('_load_torch', '_numeric_operation', 'fit_release_autoencoder'):
        monkeypatch.setattr(ae, key, _forbidden)
    for key in ('prepare_release_inputs', '_fit_state', '_transform', '_history', '_encode_content'):
        monkeypatch.setattr(release_inputs, key, _forbidden)
    with monkeypatch.context() as guard:
        guard.setattr(builtins, 'open', _forbidden)
        guard.setattr(io, 'open', _forbidden)
        assert ae_binding.verify_ae_binding(package, case.pair) is None
    assert order == ['encode_release_ae_result_package', '_admit', '_bind']
    assert package == saved and package.load_report.input_pair_binding == 'NOT_PERFORMED'


@pytest.mark.parametrize('name', ['train', 'preprocessing', 'calibration', 'policy', 'segments',
                                  'raw', 'prepared', 'configuration'])
def test_independently_valid_package_can_still_declare_an_unrelated_input(case, name):
    package = case.h30
    d = _declarations(package)
    r = package.result
    if name == 'train':
        # Same count and valid train role, but one row lacks all-normal history.
        r = replace(r, train_indices=(34, *r.train_indices[1:]),
                    preprocessing_fit_indices=(34, *r.preprocessing_fit_indices[1:]))
    elif name == 'preprocessing':
        r = replace(r, preprocessing_fit_indices=(0, *r.preprocessing_fit_indices))
    elif name == 'calibration':
        # Removing the smallest tied-tail sample keeps the saved Q99 and strict
        # exceedance count. The original calibration selection still matters.
        r = replace(r, calibration_indices=r.calibration_indices[1:],
                    calibration=replace(r.calibration, sample_count=4))
    elif name == 'policy':
        d = replace(d, audit_fit_policy='P_B')
    elif name == 'segments':
        d = replace(d, segments=(replace(d.segments[0], id='private'), *d.segments[1:]))
    else:
        key = name + '_identity' if name != 'configuration' else 'configuration_sha256'
        changed = ('c' * 64 if name == 'configuration' else
                   replace(getattr(d, key), manifest_sha256='d' * 64))
        r, d = replace(r, **{key: changed}), replace(d, **{key: changed})
    altered = contract.make_release_ae_result_package(r, d)
    assert contract.encode_release_ae_result_package(altered)
    _reject(altered, case.pair)


def test_only_explicit_pair_binding_detects_an_omitted_test_score(case):
    package = case.current
    r = package.result
    i = next(i for i, ok in enumerate(r.scored_mask) if ok and case.pair.roles[i] == 'test')
    changes = {}
    for key in ('scores', 'predictions', 'current_reconstruction_mse', 'scored_mask'):
        vector = getattr(r, key)
        changes[key] = (*vector[:i], False if key == 'scored_mask' else None, *vector[i + 1:])
    altered = contract.make_release_ae_result_package(replace(r, **changes), _declarations(package))
    _reject(altered, case.pair)


@pytest.mark.parametrize('slot', ['current', 'h30'])
def test_equal_score_counts_do_not_imply_the_same_minutes(slot):
    from tests.data_audit.fixed_cases import fixed_case
    population = fixed_case(history_failure=True)
    package = getattr(population, slot)
    ae_binding.verify_ae_binding(package, population.pair)
    result = package.result
    assert result.scored_mask[30] and not result.scored_mask[40]
    changes = {}
    for name in ('scores', 'scored_mask', 'predictions',
                 'current_reconstruction_mse', 'history_deviation_reconstruction_mse'):
        vector = list(getattr(result, name))
        vector[30], vector[40] = vector[40], vector[30]
        changes[name] = tuple(vector)
    changed = contract.make_release_ae_result_package(replace(result, **changes), _declarations(package))
    assert sum(result.scored_mask) == sum(changed.result.scored_mask)
    _reject(changed, population.pair)


@pytest.mark.parametrize('slot', ['current', 'h30'])
def test_numerically_finite_double_can_be_invalid_in_model_dtype(case, slot):
    pair = case.pair
    m = pair.prepared_minutes
    i = m.common_valid.index(True)

    def extreme(rows):
        return (*rows[:i], (1e40, *rows[i][1:]), *rows[i + 1:])

    bad = replace(pair, prepared_minutes=replace(m, current_values=extreme(m.current_values)),
                  joined_h15=extreme(pair.joined_h15), joined_h30=extreme(pair.joined_h30))
    with pytest.raises(ae.ReleaseAEError, match='^INVALID_INPUT_NUMERIC$'):
        ae._admit(bad, getattr(case, slot).context.view)
    _reject(getattr(case, slot), bad)


def test_foreign_or_stale_packages_fail_before_input_admission(case, monkeypatch):
    monkeypatch.setattr(ae, '_admit', _forbidden)
    _reject(case.package, case.pair)
    _reject('private path', None)
    stale = replace(case.current.identity, manifest_byte_count=case.current.identity.manifest_byte_count + 1)
    _reject(replace(case.current, identity=stale), case.pair)


@pytest.mark.parametrize('error', [KeyboardInterrupt, SystemExit, RuntimeError, MemoryError])
def test_private_errors_fail_closed_but_termination_propagates(monkeypatch, error):
    def fail(*args):
        raise error('private value')

    monkeypatch.setattr(contract, 'encode_release_ae_result_package', fail)
    if error in (KeyboardInterrupt, SystemExit):
        with pytest.raises(error):
            ae_binding.verify_ae_binding(None, None)
    else:
        _reject(None, None)
