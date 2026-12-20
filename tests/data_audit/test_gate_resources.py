"""Frozen artificial pressure-test evidence. No child or scale task is launched."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import pytest

from tools.data_audit import gate_resources as resource


@pytest.fixture(scope='module')
def evidence():
    return json.loads((resource.ROOT / resource.RECORD).read_bytes())


def test_receipt_distinguishes_observation_from_actual_execution(monkeypatch):
    from traffic_anomaly import _release_disk as disk

    def forbidden(*args, **kwargs):
        pytest.fail('the historical review attempted aggregation')

    monkeypatch.setattr(disk, '_aggregate_release_files', forbidden)
    report = resource.review()
    stages = report['stages']
    assert [s['rows'] for s in stages] == [10000, 100000, 2099976]
    assert [s['memory_samples'] for s in stages] == [5, 34, 818]
    assert stages[0]['windows_native_peak_working_set_observed_bytes'] == 45916160
    assert stages[0]['aggregate_peak_working_set_bytes'] == 49393664
    assert stages[0]['final_peak_working_set_bytes'] == 63025152
    assert stages[-1]['source_bytes'] == 1370754146
    assert stages[-1]['observed_elapsed_seconds'] == pytest.approx(164.13863)
    assert stages[-1]['aggregation_seconds'] == pytest.approx(161.85479)
    assert stages[-1]['aggregate_peak_working_set_bytes'] == 86716416
    assert stages[-1]['observed_database_peak_bytes'] == 254590976
    assert stages[-1]['observed_scratch_directory_peak_bytes'] == 254591122
    assert report['gate'] == 'BLOCKED' and report['execution_permitted'] is False
    assert report['real_execution'] == 'NOT_RUN' and report['real_execution_budget'] is None
    assert report['source_authentication'] == 'NOT_AUTHENTICATED'
    assert report['matched_source_count'] == 4 and report['dependency_count'] == 3
    assert report['observer_correction'] == 'VERIFIED_MATCH' and report['hardkill_residue'] == 'INCOMPLETE'
    assert report['evidence_lf_sha256'] == '4d7932801c7da33e3c801106dd8388364a1847a29887cb99a1a4725ce19e9aaa'
    digest = report.pop('review_sha256')
    payload = json.dumps(report, allow_nan=False, sort_keys=True, separators=(',', ':')).encode()
    assert sha256(payload).hexdigest() == digest


@pytest.mark.parametrize('eol', [b'\n', b'\r\n'])
def test_only_fixed_files_allow_checkout_line_endings(monkeypatch, eol):
    baseline = resource.review()
    opened = []
    original = Path.open

    def inspect(path, *args, **kwargs):
        name = path.relative_to(resource.ROOT).as_posix()
        opened.append(name)
        with original(path, *args, **kwargs) as stream:
            return BytesIO(stream.read().replace(b'\r\n', b'\n').replace(b'\n', eol))

    with monkeypatch.context() as guard:
        guard.setattr(Path, 'open', inspect)
        assert resource.review() == baseline
    assert sorted(opened) == sorted([resource.RECORD, *resource.SOURCES, *resource.DEPENDENCIES])


@pytest.mark.parametrize('name', [resource.RECORD, *resource.SOURCES, *resource.DEPENDENCIES])
def test_fixed_bytes_checked_even_when_only_one_dependency_changes(name, monkeypatch):
    original = Path.open

    def changed(path, *args, **kwargs):
        if path == resource.ROOT / name:
            return BytesIO(b'private path\n')
        return original(path, *args, **kwargs)

    with monkeypatch.context() as guard:
        guard.setattr(Path, 'open', changed)
        with pytest.raises(ValueError, match='^RESOURCE_EVIDENCE_MISMATCH$'):
            resource.review()


def test_checkout_line_endings_do_not_waive_historical_installed_identity(evidence):
    record = deepcopy(evidence)
    data = resource._read(resource._CSV)
    module = resource._CSV.removeprefix('src/core/')
    record['installed']['files'][module] = dict(byte_count=len(data), sha256=sha256(data).hexdigest())
    with pytest.raises(ValueError, match='^RESOURCE_EVIDENCE_MISMATCH$'):
        resource._source_match(record)


@pytest.mark.parametrize('edit', [
    lambda d: d.update(real_training='PASS'),
    lambda d: d['observer_correction'].update(first_parent_memory='VERIFIED_MATCH'),
    lambda d: d['observer_correction'].update(prefix_executable_numpy_and_pid_probe='FAILED'),
    lambda d: d['observer_correction'].update(original_evidence_preserved=False),
    lambda d: d['hardkill'].update(marker_status='COMPLETE'),
    lambda d: d['hardkill'].update(actual_stage_pid_matches_popen=False),
    lambda d: d['hardkill'].update(retained_scratch_metadata_unchanged=False),
    lambda d: d['hardkill'].update(existing_scratch_refused_before_source_content_open=False),
    lambda d: d['hardkill'].update(child_returncode=0),
    lambda d: d['hardkill'].update(automatic_resume=True),
    lambda d: d['scale'].reverse(),
    lambda d: d['scale'].pop(),
    lambda d: d['scale'][0].update(observer_process_identity='LAUNCHER'),
    lambda d: d['scale'][0]['child'].update(runtime_guard_attempts=['retrain']),
    lambda d: d['scale'][1]['child']['resources'].update(cleanup_status='INCOMPLETE'),
    lambda d: d['scale'][1]['child']['resources'].update(database_bytes_at_close=8192),
    lambda d: d['scale'][1]['child']['resources']['reader_receipts'].update(logical_rows=99999),
    lambda d: d['scale'][0]['child']['resources']['reader_receipts']['sources'][0].update(source_ordinal=False),
    lambda d: d['scale'][0]['child']['resources']['reader_receipts']['sources'][1].update(source_bytes=1),
    lambda d: d['scale'][2]['child'].update(extra_acceptance_source_hash_reads=5),
    lambda d: d['scale'][0]['child']['native_memory_after_aggregate'].update(peak_working_set_bytes=2**30),
    lambda d: d['scale'][1]['child']['native_memory_after_oracle'].update(peak_working_set_bytes=2**30),
    lambda d: d['scale'][0]['child']['oracle'].update(all_result_fields_checked=0),
    lambda d: d['scale'][2]['child'].update(installed_modules_verified=False),
    lambda d: d['scale'][1]['child'].update(source_content_open_observation=[1, 2, 0, 1, 1]),
    lambda d: d['scale'][0]['child']['resources'].update(query_plan=[]),
    lambda d: d['scale'][0]['child']['resources']['reader_receipts'].update(raw_read_count=0),
])
def test_provenance_recovery_and_observer_failures(evidence, edit):
    altered = deepcopy(evidence)
    edit(altered)
    with pytest.raises(ValueError, match='^RESOURCE_EVIDENCE_MISMATCH$'):
        resource._review(altered)


@pytest.mark.parametrize('changes', [
    dict(elapsed_seconds=1800.), dict(elapsed_seconds=float('nan')), dict(elapsed_seconds=.01),
    dict(parent_deadline_seconds=9999), dict(stop_reason='TIMEOUT'), dict(child_returncode=False),
    dict(direct_child_reaped=False), dict(os_hard_memory_quota=True), dict(process_tree_control=True),
    dict(observation_is_continuous=True), dict(scratch_exists_after_child=True),
    dict(observed_private_temp_members=['extra']), dict(observed_scratch_directory_peak_bytes=1),
    dict(observed_database_peak_bytes=0), dict(memory_samples=True), dict(memory_samples=0),
    dict(working_set_acceptance_target_bytes=2**31), dict(observed_working_set_peak_bytes=2**31),
    dict(windows_native_peak_working_set_observed_bytes=2**31),
])
def test_supervisor_limits_and_coverage(evidence, changes):
    altered = deepcopy(evidence)
    altered['scale'][-1]['supervisor'].update(changes)
    with pytest.raises(ValueError, match='^RESOURCE_EVIDENCE_MISMATCH$'):
        resource._review(altered)


def test_cli_is_fixed_and_redacts_evidence_errors(capsys, monkeypatch):
    assert resource.main([]) == 0
    output = capsys.readouterr()
    assert not output.err and json.loads(output.out) == resource.review()
    assert resource.main(['--input', 'private.csv']) == 2
    output = capsys.readouterr()
    assert not output.out and 'private' not in output.err

    def broken():
        raise OSError('private source location')

    monkeypatch.setattr(resource, 'review', broken)
    assert resource.main([]) == 2
    output = capsys.readouterr()
    assert not output.out and 'private' not in output.err
