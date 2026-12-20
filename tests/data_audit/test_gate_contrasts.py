"""Read-only D4 checks. Inputs are generated in memory before any guards."""
from dataclasses import asdict, replace
import json

import pytest

from tests.core import release_input_reference
from tests.core.release_input_cases import documents, make_config, make_upstream, reseal
from tools.data_audit import gate_contrasts as contrasts, gate_design
from traffic_anomaly import release_autoencoder as ae, release_inputs as inputs
from traffic_anomaly import release_model_inputs as pairing


def _case(*, test_lengths=(40, 40, 40), attack_packets=151., **options):
    # The ramp keeps the two window medians distinguishable after warm-up.
    ramp = {i: (1., float(i + 1), 1., 10., 10., 1., 0., 0., 0., 1., 1., 1., 0.) for i in range(240)}
    ramp[150] = (1., attack_packets, *ramp[150][2:])
    raw = make_upstream(lengths=(40, 40, 40, *test_lengths), continuous=True,
        value_overrides=ramp,
        roles=('train', 'validation', 'calibration') + ('test',) * len(test_lengths),
        label_overrides={150: ('attack',) * 3, 151: ('unknown', 'normal', 'attack')}, **options)
    return raw, inputs.prepare_release_inputs(raw, make_config())


@pytest.fixture(scope='module')
def case():
    return _case(invalid_indices=(164,))


def _reject(*args):
    with pytest.raises(ValueError, match='^AE_CONTRAST_MISMATCH$') as error:
        contrasts.review_ae_contrasts(*args)
    assert error.value.args == ('AE_CONTRAST_MISMATCH',)
    assert error.value.__suppress_context__


def test_only_saved_parameters_and_shared_masks_are_used(case, monkeypatch):
    raw, prepared = case
    design = gate_design.review()

    def forbid(*args, **kwargs):
        pytest.fail('review attempted to estimate, train, score or load a runtime')

    for name in ('_numeric_operation', '_load_torch', '_build_network', 'fit_release_autoencoder'):
        monkeypatch.setattr(ae, name, forbid)
    for name in ('_fit_statistics', '_fit_state', 'prepare_release_inputs'):
        monkeypatch.setattr(inputs, name, forbid)
    report = contrasts.review_ae_contrasts(raw, prepared)
    assert report == contrasts.review_ae_contrasts(raw, prepared)
    assert report['schema'] == 'G13U_AE_CONTRAST_REVIEW_V1'
    assert report['gate'] == 'BLOCKED' and report['execution_permitted'] is False
    assert report['status'] == 'INPUTS_REVIEWED' and report['missing_supply'] == []
    assert report['scope'] == 'SAVED_INPUT_AND_TEMPLATE_REVIEW_ONLY'
    assert report['model_execution'] == 'NOT_RUN' and report['model_common_valid_minutes'] is None
    assert report['replay_status'] == 'MATCHED' and report['fit_parameters'] == 'NOT_REESTIMATED'
    assert report['source_authentication'] == 'NOT_AUTHENTICATED'
    assert report['registered_source_check'] == 'NOT_PERFORMED'
    assert report['raw_identity'] == asdict(raw.identity)
    assert report['prepared_identity'] == asdict(prepared.identity)
    assert report['configuration_sha256'] == design['preparation_sha256']
    assert report['design_sha256'] == design['design_sha256']
    assert report['training_count'] == report['calibration_count'] == 10
    assert report['input_common_minutes'] == 55
    assert report['common_mask_sha256'] == inputs._mask_sha(prepared.minutes.common_valid)
    assert report['train_mask_sha256'] == inputs._mask_sha(tuple(30 <= i < 40 for i in range(240)))
    assert report['calibration_mask_sha256'] == inputs._mask_sha(tuple(110 <= i < 120 for i in range(240)))
    assert report['qualification_counts']['P_U']['test_current_attack'] == 1
    assert report['qualification_counts']['P_A']['test_current_attack'] == 2
    assert report['qualification_counts']['P_B']['test_current_normal'] == 24
    assert set(report['models']) == {'ae_current', 'ae_h15', 'ae_h30', 'ae_capacity'}
    for key, view, width, count, parameters, supported in [
        ('ae_current', 'current13', 13, 239, 288, True),
        ('ae_h15', 'h15_26', 26, 145, 509, False),
        ('ae_h30', 'h30_26', 26, 55, 509, True),
        ('ae_capacity', 'current13', 13, 239, 492, False),
    ]:
        model = report['models'][key]
        assert model['input_view'] == view and model['input_width'] == width
        assert model['input_valid_minutes'] == count and model['parameter_count'] == parameters
        assert model['release_v1_supported'] is supported
        assert model['release_view'] == (view if supported else None)
        assert model['configuration_sha256'] == gate_design._digest(design['models'][key]['configuration'])
    text = json.dumps(report, allow_nan=False)
    assert len(text) < 16384
    assert all(token not in text for token in ('2026-01', 'artificial-', 'residual_h', 'timestamps', 'train_indices'))


@pytest.mark.parametrize('indices,absent', [
    ((55,), ['validation_normal']), ((96,), ['calibration_normal']),
    ((125,), ['test_attack']), ((55, 96, 135, 175, 215),
                             ['validation_normal', 'calibration_normal', 'test_normal', 'test_attack'])])
def test_insufficient_supply_never_borrows_h15_only_minutes(indices, absent):
    report = contrasts.review_ae_contrasts(*_case(invalid_indices=indices))
    assert report['status'] == 'INSUFFICIENT_SUPPLY'
    assert report['missing_supply'] == absent
    assert report['execution_permitted'] is False and report['model_execution'] == 'NOT_RUN'
    assert (report['calibration_count'] == 0) == ('calibration_normal' in absent)


@pytest.mark.parametrize('name', ['h15', 'h30', 'current', 'history_swap'])
def test_resealed_mutation_cannot_enter_a_contrast(case, name):
    raw, saved = case
    docs = documents(dict(inputs.encode_release_input_package(saved)))
    data = docs['inputs.json']
    if name == 'history_swap':
        short, long = [data['histories'][key]['residual'] for key in ('15', '30')]
        # Exchange observable common positions, preserving all axis flags and sizes.
        i = next(i for i, ok in enumerate(saved.minutes.common_valid) if ok and short[i] != long[i])
        short[i], long[i] = long[i], short[i]
    elif name == 'current':
        data['current_values'][30][0] += 1.
    else:
        data['histories'][name[1:]]['residual'][30][0] += 1.
    bad = inputs.decode_release_input_package(reseal(docs))
    assert pairing.pair_release_model_inputs(raw, bad).prepared_identity == bad.identity
    _reject(raw, bad)


@pytest.mark.parametrize('policy,epsilon', [('P_A', 1e-6), ('P_B', 1e-6), ('P_U', 1e-4)])
def test_review_does_not_silently_switch_proposal(case, policy, epsilon):
    raw, _ = case
    prepared = inputs.prepare_release_inputs(raw, make_config(policy=policy, epsilon=epsilon))
    _reject(raw, prepared)


@pytest.mark.parametrize('key,field,value', [
    ('ae_current', 'parameter_count', True), ('ae_capacity', 'parameter_count', 288),
    ('ae_capacity', 'model_profile_id', 'private input'), ('ae_h15', 'history_window', 30),
    ('ae_h30', 'history_window', 15), ('ae_capacity', 'release_view', 'current13'),
    ('ae_h15', 'release_view', 'h15_26')])
def test_templates_cannot_impersonate_one_another(case, monkeypatch, key, field, value):
    design = gate_design.review()
    model = design['models'][key]
    if field == 'release_view':
        model[field] = value
    else:
        model['configuration'][field] = value
    design.pop('design_sha256')
    design['design_sha256'] = gate_design._digest(design)
    monkeypatch.setattr(gate_design, 'review', lambda: design)
    _reject(*case)


def test_mismatched_pairs_and_stale_identity_are_rejected(case, capsys):
    raw, saved = case
    _reject('private/path', saved)
    _reject(raw, replace(saved, identity=replace(saved.identity, manifest_sha256='b' * 64)))
    _reject(raw, _case()[1])
    assert capsys.readouterr() == ('', '')


def test_h15_only_float32_overflow_is_not_hidden_by_admissible_release_views():
    # A deliberately extreme saved scale magnifies one feature. Its past
    # 15 values agree at i=30, unlike the past 30. Current and H30 stay finite.
    one = (1., 1., 1., 10., 10., 1., 0., 0., 0., 1., 1., 1., 0.)
    two = (1., 2., *one[2:])
    raw = make_upstream(value_overrides={i: two if i < 15 or i == 30 else one for i in range(176)})
    base = inputs.prepare_release_inputs(raw, make_config())
    state = replace(base.preprocessing, scale=(1., 1e-34, *base.preprocessing.scale[2:]))
    m = base.minutes
    values, valid, _ = inputs._transform(raw.minutes, state)
    histories = tuple(inputs._history(m.timestamps, m.segment_ordinals, values, valid, w, 1e-6) for w in (15, 30))
    extreme = replace(m, current_values=values, histories=histories)
    saved = inputs._snapshot(base.context, state, extreme, base.labels)
    assert inputs.verify_release_input_derivation(raw, saved).checks.fit_parameters == 'NOT_REESTIMATED'
    pair = pairing.pair_release_model_inputs(raw, saved)
    assert all(30 in ae._admit(pair, v).common_indices for v in ('current13', 'h30_26'))
    assert pair.joined_h15[30][14] > 4e39
    _reject(raw, saved)


@pytest.mark.parametrize('unexpected', ['h15_26', 'current_ae13_capacity492'])
def test_implicit_expansion_of_old_view_acceptance_requires_review(case, monkeypatch, unexpected):
    admit = ae._admit
    monkeypatch.setattr(ae, '_admit', lambda pair, view: admit(pair, 'current13' if view == unexpected else view))
    _reject(*case)


def test_sealed_pair_helpers_cannot_exchange_joined_window_views(case, monkeypatch):
    create = pairing.pair_release_model_inputs

    def swapped(*args):
        pair = create(*args)
        return replace(pair, joined_h15=pair.joined_h30, joined_h30=pair.joined_h15)

    monkeypatch.setattr(pairing, 'pair_release_model_inputs', swapped)
    _reject(*case)


@pytest.mark.parametrize('lengths,gaps,restart', [
    ((70, 50), (), None), ((70, 50), (154,), 155), ((34, 86), (), 154),
], ids=['full-window', 'invalid-minute', 'adjacent-test-segments'])
def test_one_attack_change_has_only_a_forward_bounded_effect_on_reloaded_inputs(lengths, gaps, restart):
    # In the first test segment [120, ...), minute 150 is the first common
    # endpoint. A low vs high value changes the median rank until it expires.
    def review(packets):
        raw, saved = _case(test_lengths=lengths, attack_packets=packets, invalid_indices=gaps)
        loaded = inputs.decode_release_input_package(dict(inputs.encode_release_input_package(saved)))
        report = contrasts.review_ae_contrasts(raw, loaded)
        assert report['replay_status'] == 'MATCHED' and report['model_execution'] == 'NOT_RUN'
        m = loaded.minutes
        for history in m.histories:
            # A10's independent scalar oracle uses [i-window, i) before
            # including the attack, even for the next unknown P_U endpoint.
            expected = release_input_reference._history(m.current_values, m.prepared_valid,
                m.timestamps, m.segment_ordinals, history.window, loaded.context.configuration.epsilon)
            assert asdict(history) == expected
        return loaded, pairing.pair_release_model_inputs(raw, loaded), report

    lo, first, before = review(1.)
    hi, second, after = review(240.)
    assert before['raw_identity'] != after['raw_identity'] and lo.identity != hi.identity
    assert lo.preprocessing == hi.preprocessing and first.population == second.population
    assert before['qualification_counts'] == after['qualification_counts']
    assert before['common_mask_sha256'] == after['common_mask_sha256']
    assert lo.labels.label_kinds[150:152] == (('attack',) * 3, ('unknown', 'normal', 'attack'))
    assert [i for i, (a, b) in enumerate(zip(lo.minutes.current_values, hi.minutes.current_values,
                                          strict=True)) if a != b] == [150]
    for width, left, right in ((15, first.joined_h15, second.joined_h15),
                               (30, first.joined_h30, second.joined_h30)):
        stop = 151 + width if restart is None else 154
        assert [i for i, (a, b) in enumerate(zip(left, right, strict=True)) if a != b] == list(range(150, stop))
        if restart is not None:
            assert all(row == (None,) * 26 for row in left[154:restart + width])
            assert left[restart + width][14] is not None
