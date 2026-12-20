"""Only reviewed summaries are allowed to enter the second external comparison."""
import json
from pathlib import Path

import pytest

from tools.data_audit import gate_benchmark as check, gate_profile, gate_witness


def test_snapshot_is_reproducible_and_keeps_conflicting_provenance(capsys):
    assert check.main([]) == 0
    result = capsys.readouterr()
    assert not result.err
    assert result.out == (gate_profile.ROOT / '2026-12-21-benchmark-check.json').read_text(encoding='utf8')
    data = json.loads(result.out)
    assert data.pop('report_sha256') == check.REVIEWED_SHA256 == gate_profile._profile_digest(data)
    assert data['matched_files'] == 6 and data['matched_member_crcs'] == 5
    assert data['archive_crc_checked'] is False and data['complete_excess'] == 0
    assert data['script_matches_report'] is False
    assert data['reported_script_sha256'] != data['published_script_sha256']
    assert data['counts']['daily_pairs'] == [1, 6, 16, 15, 5]
    assert data['fields']['header_rows_bounds'] == [472, 781]
    assert data['gate'] == 'BLOCKED' and data['execution_permitted'] is False
    assert data['model_execution'] == data['formal_experiments'] == 'NOT_RUN'
    assert data['current_files_checked'] is False and data['official_checksum'] is None
    assert data['generator_commit_binding'] is data['generator_configuration_binding'] is None
    assert data['source_authentication'] == 'NOT_AUTHENTICATED'


def test_only_reads_six_registered_documents(monkeypatch):
    original = Path.open
    allowed = {*gate_profile.PINS, gate_witness.TABLE, check.TABLE}
    seen = set()

    def guarded(path, mode='r', *args, **kwargs):
        assert path.parent == gate_profile.ROOT and path.name in allowed and mode == 'rb'
        seen.add(path.name)
        return original(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', guarded)
    check.load_report()
    assert seen == allowed


def test_join_by_name_not_listing_order():
    fields = check.read_fields()
    old = gate_profile.read_evidence()[0]
    fields['integrity'].reverse()
    fields['archive_entries'].reverse()
    assert check.compare_files(fields, old) == (6, 5)


@pytest.mark.parametrize('path,value', [
    (('integrity', 5, 'bytes'), 343549014), (('integrity', 0, 'sha256'), '0' * 64),
    (('integrity', 0, 'crc32'), 'e08d4444'), (('integrity', 0, 'name'), 'tuesday.csv'),
    (('archive_entries', 0, 'matches'), 1), (('archive_entries', 1, 'file'), 'friday.csv'),
    (('archive_entries', 0, 'crc32'), '0' * 8), (('integrity_equal',), 1),
    (('complete_excess',), False), (('complete_groups',), 2099975),
    (('source_commit',), '0' * 40), (('sources', 1, 'url'), 'private'),
    (('sources', 0, 'git_blob'), '0' * 40), (('sources', 0, 'bytes'), 26351.0),
    (('script_matches_report',), True), (('reported_script_sha256',), None),
    (('sources', 0, 'sha256'), None),
])
def test_reject_changed_or_unreported_claims(monkeypatch, capsys, path, value):
    facts = check.read_fields()
    node = facts
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value if value is not None else (
        facts['sources'][0]['sha256'] if len(path) == 1 else facts['reported_script_sha256'])
    monkeypatch.setattr(check, 'read_fields', lambda: facts)
    assert check.main([]) == 2
    output = capsys.readouterr()
    assert not output.out and output.err == 'GATE_BENCHMARK_UNAVAILABLE\n'


def test_no_external_argument(monkeypatch, capsys):
    monkeypatch.setattr(check, 'read_fields', lambda: pytest.fail('no input expected'))
    assert check.main(['private.zip']) == 2
    output = capsys.readouterr()
    assert not output.out and output.err == 'GATE_BENCHMARK_NO_ARGUMENTS_EXPECTED\n'
