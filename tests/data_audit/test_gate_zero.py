"""Public summaries and artificial substitutions only. No runtime index or CSV."""
from copy import deepcopy
import json

import pytest

from tools.data_audit import gate_cross, gate_profile, gate_zero as zero


def test_registered_counts_and_qualification_limits(capsys):
    view = zero.load_report()
    assert zero.main([]) == 0
    captured = capsys.readouterr()
    assert not captured.err
    assert captured.out == (gate_profile.ROOT / '2026-12-21-zero-records.json').read_text(encoding='utf8')
    assert json.loads(captured.out) == view
    digest = view.pop('report_sha256')
    assert digest == zero.REVIEWED_SHA256 == gate_profile._profile_digest(view)
    assert view['cross_sha256'] == gate_cross.REVIEWED_SHA256
    assert view['profile_sha256'] == gate_profile.REVIEWED_PROFILE_SHA256
    assert view['conditions']['shared_config_fields'] == 13
    assert view['conditions']['i1_index_sha256'] is None
    assert view['conditions']['index_identical_across_runs'] is None
    assert view['conditions']['historical_context_verified'] is False
    assert view['conditions']['same_nonzero_eligibility_assumed'] is True
    assert view['zero'] == dict(all_source=1510, outside=8, registered=1502, cross_partition=4,
                                eligible=1498, explicit_attack=2, attempted=0)
    assert view['mixed_comparisons'] == 21
    assert view['registered_minutes'] == view['conditional_nonzero_benign_minutes'] == 2439
    assert view['invalid_minutes'] == 10
    assert view['bounds']['test_valid'] == [1180, 1190]
    assert view['bounds']['valid'] == [1478, 1488]
    assert view['bounds']['eligible_in_invalid'] == [10, 20]
    assert view['bounds']['friday']['nonzero_benign_min'] == 6366
    assert view['bounds']['friday']['strict_majority_minutes_min'] == 2
    assert view['minute_assignments'] is None and view['model_common_valid_minutes'] is None
    assert view['execution_permitted'] is False and view['gate'] == 'BLOCKED'
    assert view['model_execution'] == view['formal_experiments'] == 'NOT_RUN'
    assert view['source_authentication'] == 'NOT_AUTHENTICATED'


def test_no_paths_and_no_leaked_errors(monkeypatch, capsys):
    def fail():
        raise OSError('private text')
    monkeypatch.setattr(gate_profile, 'report_and_evidence', fail)
    assert zero.main(['private.csv']) == 2
    assert capsys.readouterr() == ('', 'GATE_ZERO_NO_ARGUMENTS_EXPECTED\n')
    assert zero.main([]) == 2
    assert capsys.readouterr() == ('', 'GATE_ZERO_UNAVAILABLE\n')


@pytest.fixture(scope='module')
def evidence():
    return gate_profile.read_evidence()


def test_reviewed_code_and_configuration(evidence):
    proof = zero.conditions(evidence)
    assert proof['shared_code_files'] == 2 and proof['g13u_index_bytes'] == 95752192
    assert proof['i1_config_sha256_lf'] == gate_cross.BASELINE_SHA256
    assert proof['duration_digits_required'] == 9


@pytest.mark.parametrize('key', ['candidate_registration', 'labels', 'supported_protocols'])
def test_shared_parameters_outside_core_hash_still_checked(evidence, key, monkeypatch):
    from tools.data_audit import c17_payload

    old = gate_profile._read_pinned(gate_cross.BASELINE, gate_cross.BASELINE_SHA256)
    changed = {**old, key: [] if key == 'supported_protocols' else {}}
    assert changed != old and c17_payload._core_hash(changed) == c17_payload._core_hash(old)
    monkeypatch.setattr(gate_profile, '_read_pinned', lambda *a: changed)
    with pytest.raises(ValueError):
        zero.conditions(evidence)


@pytest.mark.parametrize('path,value', [
    ((0, 'minute_execution_code_identity', 'status'), 'FAILED'),
    ((0, 'minute_execution_code_identity', 'phase'), 'UNKNOWN'),
    ((0, 'release_record_profile', 'index', 'bytes'), 95752192.0),
    ((0, 'resource_inventory', 'index_bytes'), 95752192.0),
    ((2, 'execution', 'base_commit'), 'a' * 40),
    ((2, 'execution', 'source_and_G12_preserved'), False),
    ((2, 'execution', 'exit_code'), False),
    ((2, 'execution', 'status'), 'FAILED'),
    ((2, 'base_commit'), 'b' * 40),
    ((2, 'actual_result', 'index', 'bytes'), 95752192.0),
    ((0, 'minute_execution_code_identity', 'source_files', 0, 'sha256'), 'b' * 64),
    ((0, 'minute_execution_code_identity', 'source_files', 2, 'lf_normalized_sha256'), 'b' * 64),
    ((0, 'release_record_profile', 'index', 'sha256'), 'b' * 64),
    ((0, 'release_record_profile', 'index', 'bytes'), 0),
    ((0, 'release_record_profile', 'duplicates', 'groups'), 1),
    ((0, 'time_only_label_blind_profile', 'files', 0, 'duration_raw_max'), 1_000_000_001),
    ((0, 'minute_audit', 'files', 3, 'flow_reasons', 'cross_partition'), 5),
    ((0, 'minute_audit', 'unplaced_invalid_rows'), False),
    ((2, 'execution', 'execution_files', 0, 'path'), 'private'),
    ((2, 'execution', 'execution_files', 1, 'local_byte_sha256'), 'c' * 64),
    ((2, 'execution', 'execution_files', 2, 'lf_normalized_sha256'), 'e' * 64),
    ((2, 'all_protected_bytes_and_hashes_unchanged'), 1),
    ((2, 'actual_result', 'index', 'mode'), 'CHANGED'),
    ((2, 'actual_result', 'index', 'core_config_sha256'), 'a' * 64),
    ((2, 'actual_result', 'index', 'sha256_after'), 'b' * 64),
    ((2, 'actual_result', 'protocol_counts', '0'), 1509),
    ((2, 'actual_result', 'unresolved_source_protocol'), False),
    ((2, 'actual_result', 'flow_reasons', 'cross_partition'), 455),
    ((2, 'actual_result', 'files', 0, 'eligible_completed_records'), 367566),
    ((2, 'actual_result', 'files', 3, 'file_id'), 'input_1'),
    ((2, 'actual_result', 'files', 3, 'protocol_counts', '0'), 280),
])
def test_conditions_do_not_accept_mismatched_context(evidence, path, value):
    altered = deepcopy(evidence)
    owner = altered
    for k in path[:-1]:
        owner = owner[k]
    owner[path[-1]] = value
    with pytest.raises(ValueError):
        zero.conditions(altered)
