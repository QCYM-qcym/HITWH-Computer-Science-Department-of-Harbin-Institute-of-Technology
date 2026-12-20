"""Exercise accounting and stop reasons on small invented resource records."""
from dataclasses import replace
import json

import pytest

from tools.data_audit import gate_budget as budget


def _obs():
    return budget.Observation(source_count=5, source_bytes=1_152_270_765, logical_rows=2_099_976,
        calendar_minutes=2439, database_bytes=254_590_976, working_set_bytes=86_716_416,
        task_bytes=254_591_122, read_seconds=161.86, elapsed_seconds=164.14,
        direct_child=True, reaped=True, cleanup='CLEANED', exit_code=0, attempts=1,
        output_bytes=4_500_000, logged_bytes=7_522)


def test_positive_observation_does_not_approve():
    assessment = budget.assess_observation(_obs())
    assert assessment == dict(scope='DRAFT_OBSERVATION_LIMITS_ONLY',
        findings=[], gate='BLOCKED', execution_permitted=False)


@pytest.mark.parametrize('name,value,reason', [
    ('source_bytes', 1_152_270_764, 'SOURCE_MISMATCH'),
    ('source_count', 6, 'SOURCE_MISMATCH'), ('logical_rows', 2_099_977, 'SOURCE_MISMATCH'),
    ('calendar_minutes', 2438, 'SOURCE_MISMATCH'),
    ('database_bytes', 512*2**20 + 4096, 'DATABASE_LIMIT'),
    ('working_set_bytes', 1024*2**20 + 1, 'WORKING_SET_LIMIT'),
    ('task_bytes', 768*2**20 + 1, 'TASK_LIMIT'),
    ('read_seconds', 900.0, 'AGGREGATION_TIMEOUT'), ('elapsed_seconds', 1790., 'TASK_TIMEOUT'),
    ('direct_child', False, 'PROCESS_UNVERIFIED'), ('reaped', False, 'CHILD_NOT_REAPED'),
    ('cleanup', 'INCOMPLETE', 'CLEANUP_INCOMPLETE'), ('exit_code', 1, 'NONZERO_EXIT'),
    ('attempts', 2, 'ATTEMPT_COUNT'), ('output_bytes', 43_732_993, 'OUTPUT_LIMIT'),
    ('logged_bytes', 4*2**20 + 1, 'LOG_LIMIT'),
])
def test_limits(name, value, reason):
    result = budget.assess_observation(replace(_obs(), **{name: value}))
    assert reason in result['findings']
    assert result['gate'] == 'BLOCKED' and result['execution_permitted'] is False


@pytest.mark.parametrize('name,value', [
    ('logical_rows', True), ('elapsed_seconds', float('inf')), ('read_seconds', float('nan')),
    ('task_bytes', -1), ('direct_child', 1), ('exit_code', False), ('cleanup', 'private/path'),
    ('working_set_bytes', None), ('database_bytes', 0),
])
def test_malformed_observations(name, value):
    with pytest.raises(ValueError, match='^INVALID_OBSERVATION$'):
        budget.assess_observation(replace(_obs(), **{name: value}))


def test_impossible_measurements_and_multiple_failures():
    result = budget.assess_observation(replace(_obs(), task_bytes=1, read_seconds=960.0,
                                              direct_child=False, reaped=False))
    assert {'INCOHERENT_OBSERVATION', 'AGGREGATION_TIMEOUT', 'PROCESS_UNVERIFIED',
            'CHILD_NOT_REAPED'} <= set(result['findings'])


def test_proposal_reuses_bound_aggregate_and_reports_no_paths():
    result = budget.review()
    assert result['status'] == 'PROPOSED_NOT_APPROVED'
    assert result['gate'] == 'BLOCKED' and result['execution_permitted'] is False
    assert result['declared_budget'] is None and result['real_resource_observations'] is None
    assert result['scope'] == 'SINGLE_CURRENT13_IF_TRIAL_PROPOSAL'
    assert result['max_payload_output_bytes'] == sum(result['payload_limits'].values()) == 43_732_992
    assert result['maximum_new_source_bytes'] == 0
    assert result['historical_scale']['rows'] == 2_099_976
    assert result['historical_scale']['source_bytes'] == 1_370_754_146
    assert result['proposal']['source_bytes'] == 1_152_270_765
    assert 'absolute_path' not in json.dumps(result)


@pytest.mark.parametrize('reseal', [False, True])
def test_stale_or_altered_observations_do_not_become_evidence(monkeypatch, reseal):
    evidence = budget.gate_resources.review()
    evidence['stages'][-1]['working_directory'] = 'private/path'
    if reseal:
        evidence.pop('review_sha256')
        evidence['review_sha256'] = budget.gate_design._digest(evidence)
    monkeypatch.setattr(budget.gate_resources, 'review', lambda: evidence)
    with pytest.raises(ValueError):
        budget.review()


def test_report_only_command_rejects_paths_and_unsound_receipts(capsys, monkeypatch):
    assert budget.main([]) == 0
    assert json.loads(capsys.readouterr().out) == budget.review()
    assert budget.main(['--run', 'private/path']) == 2
    err = capsys.readouterr()
    assert not err.out and 'private' not in err.err
    monkeypatch.setattr(budget.gate_resources, 'review', lambda: {})
    assert budget.main([]) == 2
    err = capsys.readouterr()
    assert not err.out and 'RESOURCE_REVIEW_MISMATCH' in err.err


def test_bad_observation_summary_does_not_become_proposal(monkeypatch):
    evidence = budget.gate_resources.review()
    evidence['real_execution'] = 'APPROVED'
    monkeypatch.setattr(budget.gate_resources, 'review', lambda: evidence)
    with pytest.raises(ValueError):
        budget.review()
