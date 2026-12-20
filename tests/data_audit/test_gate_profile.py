"""Regressions for static release compatibility, never the captured flows."""
import json
from datetime import datetime
from pathlib import Path

import pytest

from tools.data_audit import gate_profile as gate
from traffic_anomaly import release_inputs, release_minute_cli


def test_rechecked_profile_rejects_stale_claims_and_recomputed_other_digest():
    profile = gate.report()
    assert gate.require_reviewed(profile) is None
    for change in [dict(source_rows=0), dict(profile_sha256='x'*64), dict(execution_permitted=0),
                   dict(source_rows=float('inf')), dict(operations={}), dict(extra=1)]:
        with pytest.raises(gate.ProfileError, match='^PROFILE_MISMATCH$'):
            gate.require_reviewed(dict(profile, **change))
    assert profile == gate.report()


def test_summary_and_diagnostics_share_one_verified_read(monkeypatch):
    expected = gate.report()
    loaded = gate.read_evidence()
    calls = []
    monkeypatch.setattr(gate, "read_evidence", lambda: (calls.append(True), loaded)[1])
    summary, evidence = gate.report_and_evidence()
    assert evidence is loaded and len(calls) == 1
    assert summary == expected and summary["profile_sha256"] == gate.REVIEWED_PROFILE_SHA256


def test_public_evidence_only(monkeypatch):
    # The preflight may check parser definitions, never open streams or fit state.
    def forbidden(*args, **kwargs):
        pytest.fail("execution was attempted")

    monkeypatch.setattr(release_minute_cli, "_preflight", forbidden)
    monkeypatch.setattr(release_inputs, "_fit_state", forbidden)
    opened = []
    real_open = Path.open

    def guarded(self, *args, **kwargs):
        opened.append(self.name)
        return real_open(self, *args, **kwargs)

    with monkeypatch.context() as m:
        m.setattr(Path, "open", guarded)
        result = gate.report()
    assert sorted(opened) == sorted(gate.PINS)
    assert result["gate"] == "BLOCKED"
    assert result["execution_permitted"] is False
    assert result["model_common_valid_minutes"] is None
    assert result["source_authentication"] == "NOT_AUTHENTICATED"
    assert result["source_bytes"] == 1_152_270_765
    assert result["source_rows"] == 2_099_976
    assert [s["rows"] for s in result["resources"]] == [371624, 322078, 496641, 362076, 547557]
    assert result["calendar_minutes"] == 2439
    assert result["valid_minutes"] == 2429
    assert result["observed_label_category_pairs"] == 39
    assert result["row_classes"] == {"normal": 1582566, "attack": 505431, "attempted": 11979}
    assert [s["h15"] for s in result["segments"]] == [165, 103, 163, 469, 490, 467, 465]
    assert [s["h30"] for s in result["segments"]] == [150, 88, 148, 454, 475, 452, 450]
    assert all("T" in s["start"] and "." not in s["end"] for s in result["segments"])
    assert len(result["profile_sha256"]) == 64
    assert result == gate.report()
    assert "path" not in json.dumps(result)
    assert "NOT_RUN" in result["operations"].values()


@pytest.mark.parametrize("stamp", ["2017-07-03 11:56:00", "2017-07-03 11:56:00.000000"])
def test_only_changes_lexical_form(stamp):
    with pytest.raises(ValueError):
        release_minute_cli._time(stamp)
    value = gate.minute(stamp)
    assert value == "2017-07-03T11:56:00"
    assert release_minute_cli._time(value) == datetime.fromisoformat(stamp)


@pytest.mark.parametrize("stamp", [
    "2017-07-03 11:56:00.0000001", "2017-07-03 11:56:00.000001",
    "2017-07-03 11:56:01", "2017-07-03 11:56:00Z", "2017-07-03 11:56:00+01:00",
    "2017-07-03", "2017-02-30 11:56:00", None, False,
])
def test_no_rounding_no_timezone_assumption(stamp):
    with pytest.raises(gate.ProfileError):
        gate.minute(stamp)


@pytest.mark.parametrize("edit", [
    lambda o, c, a: c["expected_input_order"].reverse(),
    lambda o, c, a: c["columns"].update(fwd_packets="Total Bwd packets", bwd_packets="Total Fwd Packet"),
    lambda o, c, a: a.update(all_protected_bytes_and_hashes_unchanged=False),
    lambda o, c, a: a["execution"].update(status="FAILED"),
    lambda o, c, a: a["actual_result"].update(source_sha_binding="NOT_VERIFIED"),
    lambda o, c, a: a["actual_result"].update(extraction_receipt_binding="UNVERIFIED"),
    lambda o, c, a: a["decision"].update(real_training="COMPLETED"),
    lambda o, c, a: a["actual_result"]["candidate"].update(current_width=12),
    lambda o, c, a: c["expected_inputs"][0].update(sha256="0"*64),
    lambda o, c, a: o["extraction"]["members"][0].update(name="monday.csv"),
    lambda o, c, a: o["extraction"]["members"][1].update(bytes=1),
    lambda o, c, a: c["candidate_registration"]["segments"][0].update(start="2017-07-03 11:55:00"),
    lambda o, c, a: c["expected_header"].reverse(),
    lambda o, c, a: c["feature_order"].reverse(),
    lambda o, c, a: o["time_only_label_blind_profile"]["files"][0].update(fractional_digit_counts={"3":371624}),
    lambda o, c, a: o["time_only_label_blind_profile"]["files"][2].update(duration_raw_max=86_400_000_001),
    lambda o, c, a: o["time_only_label_blind_profile"]["files"][3].update(invalid_timestamp=1),
    lambda o, c, a: c["time"].update(duration_unit="ms"),
    lambda o, c, a: a["decision"].update(Data_Gate="PASSED"),
    lambda o, c, a: a["actual_result"].update(model_common_valid_minutes=1831),
    lambda o, c, a: a["actual_result"]["files"][0].update(rows=0),
    lambda o, c, a: a["actual_result"]["label_category_counts"][0].update(rows=1),
    lambda o, c, a: a["actual_result"]["files"][0]["label_category_counts"][0].update(label="other"),
    lambda o, c, a: a["actual_result"]["policies"]["P_A"]["segments"][5].update(common_input_valid=1),
    lambda o, c, a: a["actual_result"]["policies"]["P_U"]["segments"][1]["valid_intervals"][0].update(minutes=120),
])
def test_conflicting_metadata_never_unlocks_a_run(edit):
    docs = gate.read_evidence()
    edit(*docs[:3])
    with pytest.raises(gate.ProfileError):
        gate._check(*docs)


@pytest.mark.parametrize("edit", [
    lambda old, cfg, audit, author: author["files"].reverse(),
    lambda old, cfg, audit, author: cfg["time"].update(interpretation="VERIFIED_UTC"),
    lambda old, cfg, audit, author: cfg["time"].update(physical_quantization="CERTIFIED"),
    lambda old, cfg, audit, author: author["author_notebook"].update(blob="fake"),
    lambda old, cfg, audit, author: audit["actual_result"]["strict"].update(coverage="CERTIFIED"),
    lambda old, cfg, audit, author: author["files"][2]["labels"].update({"DoS Slowloris": 3997}),
    lambda old, cfg, audit, author: author["files"][2]["attempted_categories"].pop("5"),
    lambda old, cfg, audit, author: author["extractor"]["header"].reverse(),
    lambda old, cfg, audit, author: author["limitations"].update(archive_to_generator_binding="VERIFIED"),
    lambda old, cfg, audit, author: old["release_record_profile"]["files"][1].update(bytes=1),
    lambda old, cfg, audit, author: audit["actual_result"]["files"][1].update(source_labels={}),
    lambda old, cfg, audit, author: audit["actual_result"]["files"][2]["label_category_counts"][0].update(rows=1),
])
def test_different_provenance_is_rejected(edit):
    docs = gate.read_evidence()
    edit(*docs)
    with pytest.raises(gate.ProfileError):
        gate._check(*docs)


def test_author_evidence_separates_matching_counts_from_binding():
    r = gate.report()
    assert r["source_evidence"]["day_count"] == 5
    assert r["source_evidence"]["label_day_entries"] == 31
    assert r["source_evidence"]["attempted_category_day_entries"] == 17
    assert r["source_evidence"]["release_columns"] == 91
    assert r["source_evidence"]["extractor_columns"] == 89
    assert r["source_evidence"]["archive_to_generator_binding"] == "UNVERIFIED"


def test_changed_document_and_truncation_are_rejected(tmp_path, monkeypatch):
    path = tmp_path / next(iter(gate.PINS))
    monkeypatch.setattr(gate, "ROOT", tmp_path)
    with pytest.raises(gate.ProfileError, match="MISSING_EVIDENCE"):
        gate.read_evidence()
    path.write_bytes(b"{}\n")
    with pytest.raises(gate.ProfileError, match="CHANGED_EVIDENCE"):
        gate.read_evidence()
    path.write_bytes(b" " * (1 + gate._MAX_BYTES))
    with pytest.raises(gate.ProfileError, match="DOCUMENT_LIMIT"):
        gate.read_evidence()


def test_no_success_payload_or_private_text_on_failure(monkeypatch, capsys):
    def broken():
        raise OSError("private file contents")

    monkeypatch.setattr(gate, "read_evidence", broken)
    assert gate.main([]) != 0
    out, err = capsys.readouterr()
    assert out == ""
    assert "private" not in err and "BLOCKED" in err
    assert gate.main(["--run", "private"]) != 0
    out, err = capsys.readouterr()
    assert out == "" and "private" not in err
