"""Only committed metadata, never the six data objects or a remote request."""
from hashlib import sha256
import json
from pathlib import Path

import pytest

from tools.data_audit import gate_profile, gate_witness as witness


def test_report_reproduces_registered_snapshot_and_preserves_unknowns(capsys):
    result = witness.load_report()
    assert witness.main([]) == 0
    output = capsys.readouterr()
    assert output.out == (gate_profile.ROOT / '2026-12-21-external-check.json').read_text(encoding='utf8')
    assert not output.err and json.loads(output.out) == result
    digest = result.pop('report_sha256')
    assert witness.REVIEWED_SHA256 == digest == gate_profile._profile_digest(result)
    assert result['scope'] == 'THIRD_PARTY_RECORDED_METADATA_ONLY'
    assert result['profile_sha256'] == gate_profile.REVIEWED_PROFILE_SHA256
    assert result['gate'] == 'BLOCKED' and result['execution_permitted'] is False
    assert result['model_common_valid_minutes'] is None
    assert result['model_execution'] == result['formal_experiments'] == 'NOT_RUN'
    assert result['source_authentication'] == 'NOT_AUTHENTICATED'
    assert result['files']['matched'] == 6 and result['counts']['matched_groups'] == 16
    assert result['counts']['affected_rows'] == 5 and result['counts']['nonfinite_cells'] == 10
    assert result['source'] == 'Prohori' and result['distinct_third_party_projects'] == 1
    assert result['checked_date'] == '2026-10-30' and result['acquisition_date'] == '2026-10-23'
    for key in ('official_checksum', 'generator_commit_binding', 'generator_configuration_binding'):
        assert result[key] is None
    for key in ('current_files_checked', 'upstream_text_read_at_runtime', 'relabelled'):
        assert result[key] is False
    for fragment in ('https://', '.zip', '.csv', '97fdb91d339e2d8cf'):
        assert fragment not in output.out


def test_cli_opens_only_pinned_metadata(monkeypatch):
    read = Path.open
    seen = set()

    def guarded(path, mode='r', *args, **kwargs):
        assert path.parent == gate_profile.ROOT and mode == 'rb'
        assert path.name in {*gate_profile.PINS, witness.TABLE}
        seen.add(path.name)
        return read(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', guarded)
    witness.load_report()
    assert seen == {*gate_profile.PINS, witness.TABLE}


def test_no_caller_selected_reference_or_detail(monkeypatch, capsys):
    monkeypatch.setattr(witness, 'read_fields', lambda: pytest.fail('should not open an argument'))
    assert witness.main(['private.zip']) == 2
    output = capsys.readouterr()
    assert not output.out and output.err == 'GATE_WITNESS_NO_ARGUMENTS_EXPECTED\n'
    monkeypatch.setattr(witness, 'read_fields', lambda: (_ for _ in ()).throw(OSError('private')))
    assert witness.main([]) == 2
    output = capsys.readouterr()
    assert not output.out and output.err == 'GATE_WITNESS_UNAVAILABLE\n'


def test_local_manifest_lf_pin_handles_checkout_only(monkeypatch, tmp_path):
    raw = (gate_profile.ROOT / witness.TABLE).read_bytes().replace(b'\r\n', b'\n')
    assert sha256(raw).hexdigest() == witness.TABLE_SHA256
    monkeypatch.setattr(gate_profile, 'ROOT', tmp_path)
    target = tmp_path / witness.TABLE
    with pytest.raises(ValueError, match='MISSING_EVIDENCE'):
        witness.read_fields()
    target.write_bytes(raw.replace(b'\n', b'\r\n'))
    assert witness.read_fields() == json.loads(raw)
    target.write_bytes(raw.replace(b'2026-10-30', b'2026-10-31'))
    with pytest.raises(ValueError, match='CHANGED_EVIDENCE'):
        witness.read_fields()


@pytest.mark.parametrize('field', ['scope', 'source', 'commit', 'checked', 'access_date', 'registry_lines',
                                    'manifest_lines', 'published_summary_lines', 'files', 'extra'])
def test_source_binding_checks_unprojected_fields(monkeypatch, field):
    fields = witness.read_fields()
    fields[field] = None
    monkeypatch.setattr(witness, 'read_fields', lambda: fields)
    with pytest.raises(ValueError, match='^GATE_WITNESS_UNAVAILABLE$'):
        witness.load_report()


@pytest.mark.parametrize('name', ['path', 'url', 'sha'])
def test_changed_reference_target_is_rejected(monkeypatch, name):
    fields = witness.read_fields()
    fields['files'][0][name] = fields['files'][1][name]
    monkeypatch.setattr(witness, 'read_fields', lambda: fields)
    with pytest.raises(ValueError, match='^GATE_WITNESS_UNAVAILABLE$'):
        witness.load_report()


@pytest.mark.parametrize('key', ['official_checksum', 'generator_commit_binding', 'generator_configuration_binding'])
def test_no_authentication_by_substitution(monkeypatch, key):
    profile, evidence = gate_profile.report_and_evidence()
    evidence[0][key] = evidence[0]['acquisition']['sha256']
    monkeypatch.setattr(gate_profile, 'report_and_evidence', lambda: (profile, evidence))
    with pytest.raises(ValueError, match='^GATE_WITNESS_UNAVAILABLE$'):
        witness.load_report()


def test_changed_acquisition_date_does_not_establish_a_timeline(monkeypatch):
    profile, evidence = gate_profile.report_and_evidence()
    evidence[0]['acquisition']['completed_at'] = '2026-10-31T00:00:00+00:00'
    monkeypatch.setattr(gate_profile, 'report_and_evidence', lambda: (profile, evidence))
    with pytest.raises(ValueError, match='^GATE_WITNESS_UNAVAILABLE$'):
        witness.load_report()
