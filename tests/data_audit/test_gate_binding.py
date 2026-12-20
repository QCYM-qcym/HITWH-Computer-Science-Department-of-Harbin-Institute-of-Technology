"""Adversarial cross-stage agreement tests. Every receipt here is artificial."""
from copy import deepcopy

import pytest

from tools.data_audit import gate_binding as binding


def test_published_counts_cross_check_only_and_configuration_drift():
    profile, data = binding.gate_profile.report_and_evidence()
    proposed = binding.gate_design.review()
    expected = binding.gate_population._summary(data[2])
    assert binding.gate_population._summarize_measured(data[2]['actual_result']) == expected
    assert sum(s['h30'] for s in profile['segments']) == 2217
    # Only arithmetic on the prior audit. Do not fabricate a passing disk result.
    source = dict(profile_sha256=profile['profile_sha256'], raw_identity={'test': 'toy'},
                  population=dict(policies=expected))
    counts = {}
    for key, (n, a, u) in {'P_U': (1128,266,437), 'P_B': (1421,410,0), 'P_A': (1128,703,0)}.items():
        counts[key] = dict(train_full_history_normal=150, calibration_full_history_normal=148,
                           validation_current_normal=88, validation_current_attack=0,
                           validation_current_unknown=0, test_current_normal=n,
                           test_current_attack=a, test_current_unknown=u)
    summary = dict(configuration_sha256=proposed['preparation_sha256'], raw_identity={'test': 'toy'},
                   preprocessing_count=150, training_count=150, calibration_count=148,
                   input_common_minutes=2217, qualifications=counts,
                   validation_full_history_normal=dict.fromkeys(counts, 88))
    binding._require_design_match(source, summary, proposed)
    for value in (87, 88., True):
        changed = dict(summary['validation_full_history_normal'], P_B=value)
        with pytest.raises(ValueError):
            binding._require_design_match(source, dict(summary, validation_full_history_normal=changed), proposed)
    # A pair of internally matching reports still must agree with the
    # registered validation segment, including its normal history.
    before, after = deepcopy(source), deepcopy(summary)
    before['population']['policies']['P_A']['validation_normal'] = 87
    after['validation_full_history_normal']['P_A'] = 87
    with pytest.raises(ValueError):
        binding._require_design_match(before, after, proposed)
    for key, val in [('training_count', 149), ('calibration_count', 148.0),
                     ('input_common_minutes', 1831), ('preprocessing_count', 151),
                     ('raw_identity', {'test': 'other'}), ('configuration_sha256', 'c'*64)]:
        with pytest.raises(ValueError):
            binding._require_design_match(source, dict(summary, **{key: val}), proposed)
    with pytest.raises(ValueError):
        binding._require_design_match(source, summary, dict(proposed, execution_permitted=True))


def _receipts():
    raw = dict(profile_id='c17-release-minute-package-v1',
               context_sha256='1'*64, manifest_sha256='2'*64, manifest_byte_count=523)
    scope = dict(gate='BLOCKED', execution_permitted=False, source_authentication='NOT_AUTHENTICATED')
    profile = binding.gate_profile.REVIEWED_PROFILE_SHA256
    before = dict(scope, raw_identity=raw, profile_sha256=profile)
    after = dict(scope, raw_identity=deepcopy(raw), model_common_valid_minutes=None,
                 status='MATCHED', profile_sha256=profile, scope='PUBLISHED_AGGREGATES_ONLY')
    return before, after


@pytest.mark.parametrize('stage,key,value', [
    (0, 'profile_sha256', 'f'*64), (1, 'profile_sha256', 'f'*64),
    (0, 'execution_permitted', 0), (1, 'execution_permitted', True),
    (0, 'source_authentication', 'VERIFIED'), (0, 'gate', 'PASS'),
    (1, 'status', 'NOT_CHECKED'), (1, 'gate', 'PASSED'),
    (1, 'scope', 'FULL_SOURCE'), (1, 'model_common_valid_minutes', 0),
    (1, 'raw_identity', None),
])
def test_same_approval_and_binding_required(stage, key, value):
    parts = _receipts()
    parts[stage][key] = value
    with pytest.raises(ValueError):
        binding._agree(*parts)


@pytest.mark.parametrize('stage,key,value', [
    (0, 'model_common_valid_minutes', 1831),
    (1, 'source_authentication', 'AUTHENTICATED'),
    (0, 'operations', {'real_training': 'RAN'}),
])
def test_inconsistent_claims_are_not_carried_forward(stage, key, value):
    parts = _receipts()
    parts[stage][key] = value
    with pytest.raises(ValueError):
        binding._agree(*parts)


def test_partial_identity_match_is_never_enough():
    left, right = _receipts()
    binding._agree(left, right)
    right['raw_identity']['manifest_byte_count'] += 1
    with pytest.raises(ValueError):
        binding._agree(left, right)


def test_do_not_trust_missing_or_coerced_inner_fields():
    left, right = _receipts()
    left['raw_identity']['manifest_byte_count'] = 523.0
    with pytest.raises(ValueError):
        binding._agree(left, right)
    del left['raw_identity']['manifest_byte_count']
    del right['raw_identity']['manifest_byte_count']
    with pytest.raises(ValueError):
        binding._agree(left, right)


@pytest.mark.parametrize('call', ['verify_derivation','verify_before_save','verify_chain'])
def test_unknown_objects_rejected_without_disclosure(call):
    class Sentinel:
        def __getattr__(self, key):
            pytest.fail('untrusted property reached')
    values = (Sentinel(),) * (2 if call == 'verify_before_save' else 4)
    with pytest.raises(ValueError) as raised:
        getattr(binding, call)(*values)
    assert str(raised.value) in ('DERIVATION_MISMATCH', 'GATE_BINDING_MISMATCH')
