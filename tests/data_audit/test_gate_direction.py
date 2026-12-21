"""Direction report joins old observations; it must not admit new data."""
import json
from pathlib import Path

import pytest

from tools.data_audit import (gate_benchmark, gate_cross, gate_direction as check, gate_profile,
                              gate_timing, gate_witness, gate_zero)


def test_snapshot_and_independent_conditional_claims(capsys):
    assert check.main([]) == 0
    output = capsys.readouterr()
    assert not output.err
    assert output.out == (gate_profile.ROOT / '2026-12-21-directional-inputs.json').read_text(encoding='utf8')
    r = json.loads(output.out)
    assert r.pop('report_sha256') == check.REVIEWED_SHA256 == gate_profile._profile_digest(r)
    assert r['benchmark_sha256'] == gate_benchmark.REVIEWED_SHA256
    assert r['timing_sha256'] == gate_timing.REVIEWED_SHA256
    assert r['zero_sha256'] == gate_zero.REVIEWED_SHA256
    assert r['script_matches_report'] is r['execution_permitted'] is False
    assert r['gate'] == 'BLOCKED' and r['source_authentication'] == 'NOT_AUTHENTICATED'
    assert r['generator_commit_binding'] is r['generator_configuration_binding'] is None
    assert r['score_changes'] is r['model_common_valid_minutes'] is None
    assert r['model_execution'] == r['formal_experiments'] == 'NOT_RUN'
    assert r['lengths']['max_directional_sum'] == 1_201_194_287
    assert r['lengths']['coarse_max'] == 1_799_993_999
    assert r['backward']['empty_bwd'] == 55_069
    assert r['backward']['has_bwd_zero_length_min'] == 276_845
    assert r['backward']['common_code0_minutes_min'] == 885
    h = r['history']
    assert (h['h15_min'], h['h30_min']) == (1659, 1689)
    assert [d['h15_min'] for d in h['days']] == [454, 475, 333, 397]
    assert [d['h30_min'] for d in h['days']] == [454, 475, 348, 412]
    high = h['high_normal']
    assert high['P_U'] == high['P_A'] == dict(current_min=10, h15_min=22, h30_min=22)
    assert high['P_B'] == dict(current_min=10, h15_min=24, h30_min=26)


def test_only_pinned_documents(monkeypatch):
    allowed = {*gate_profile.PINS, gate_witness.TABLE, gate_benchmark.TABLE, gate_cross.BASELINE}
    seen = set()
    original = Path.open

    def guarded(path, mode='r', *args, **kw):
        assert path.parent == gate_profile.ROOT and path.name in allowed and mode == 'rb'
        seen.add(path.name)
        return original(path, mode, *args, **kw)

    monkeypatch.setattr(Path, 'open', guarded)
    check.load_report()
    assert seen == allowed


def test_no_arguments_or_partial_output(capsys):
    assert check.main(['private']) == 2
    out = capsys.readouterr()
    assert not out.out and out.err == 'GATE_DIRECTION_NO_ARGUMENTS_EXPECTED\n'


@pytest.fixture(scope="module")
def reviewed_body():
    return check._report()


@pytest.mark.parametrize('field, value', [
    ('script_matches_report', True), ('current_files_checked', True),
    ('generator_commit_binding', 'assume'), ('score_changes', 0),
    ('execution_permitted', True), ('model_common_valid_minutes', 1831),
    ('assumptions', []), ('history', {}), ('backward', {})
])
def test_rejects_unbound_changes(monkeypatch, capsys, reviewed_body, field, value):
    r = reviewed_body.copy()
    r[field] = value
    monkeypatch.setattr(check, '_report', lambda: r)
    assert check.main([]) == 2
    out = capsys.readouterr()
    assert not out.out and out.err == 'GATE_DIRECTION_UNAVAILABLE\n'
