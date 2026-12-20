"""Check published G13U records against the release adapters without opening data.

This repository-only probe cannot grant approval, produce a runnable spec, or
consume a file path. A successful check means only static compatibility.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sys

from traffic_anomaly import _release_csv as csv
from traffic_anomaly import _release_minutes as minutes
from traffic_anomaly import release_inputs as inputs
from traffic_anomaly import release_minute_cli as cli
from traffic_anomaly import release_minute_contract as raw
from tools.data_audit import gate_days
from tools.data_audit.c17_improved import _local_file
from traffic_anomaly.candidate_inputs import G13U_FEATURE_NAMES


# Text evidence can have different checkout line endings. The source file
# identities inside the records, in contrast, are always exact byte hashes.
ROOT = Path(__file__).resolve().parents[2] / "docs" / "research"
PINS = {
    "2026-10-23-c17-i1-payload-audit.json": "2ac2e88ecde8930d33e1f31b8253e723a13810b16cf40a24b9488ba58956357c",
    "2026-10-24-c17-g13u-config.json": "77c6122086f237e6b816ab4c0a05608d43b25c9e3e37fc45a7c1a47d487d163b",
    "2026-10-24-c17-g13u-audit.json": "03369ffa2dbef4d867103d14e59352ecdaf44bd1d929dcf91fd74a1ae99d3a99",
    "2026-12-21-gate-source-counts.json": "bff399adadbd27ef40f2540249aafb06c10fc409f5280f6558062f9b0d61e7e6",
}
_SCHEDULE = ("train", "validation", "calibration", "test_tuesday", "test_wednesday",
             "test_thursday", "test_friday")
_NOT_RUN = ("preprocessing", "real_training", "scoring", "score_calibration")
_MAX_BYTES = 1 << 20


class ProfileError(ValueError):
    """A fixed reason code, never an input value."""


def _require(condition, code):
    if not condition:
        raise ProfileError(code)


def _read_pinned(name, digest):
    """Internal constants only. Do not accept a path or hash from the CLI."""
    path = ROOT / name
    try:
        path = _local_file(path)
    except (OSError, ValueError):
        raise ProfileError("MISSING_EVIDENCE") from None
    with path.open("rb") as source:
        data = source.read(_MAX_BYTES + 1)
    _require(len(data) <= _MAX_BYTES, "DOCUMENT_LIMIT")
    data = data.replace(b"\r\n", b"\n")
    _require(hashlib.sha256(data).hexdigest() == digest, "CHANGED_EVIDENCE")
    return json.loads(data.decode("utf-8"))


def read_evidence():
    return tuple(_read_pinned(name, digest) for name, digest in PINS.items())


def minute(stamp):
    # datetime.fromisoformat alone silently truncates sub-microsecond digits.
    _require(type(stamp) is str and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:00(?:\.000000)?", stamp),
        "NON_MINUTE_BOUNDARY")
    try:
        value = datetime.fromisoformat(stamp)
        normalized = value.isoformat(timespec="seconds")
        _require(cli._time(normalized) == value, "CLI_CLOCK_MISMATCH")
    except ValueError:
        raise ProfileError("INVALID_BOUNDARY") from None
    return normalized


def _resources(old, config, audit):
    captured = old["time_only_label_blind_profile"]
    sources = config["expected_input_order"]
    extracted = old["extraction"]["members"]
    by_name = {m["name"]: m for m in extracted}
    protected = {item["path"].split("/")[-1]: item for item in audit["protected_baseline_files"]}
    _require(len(extracted) == len(by_name) == len(sources) == 5
             and sources == old["file_id_order"] == [f["file"] for f in captured["files"]]
             and set(sources) == by_name.keys(), "SOURCE_ORDER")
    acquisition = old["acquisition"]
    _require(acquisition["sha256"] == acquisition["stream_sha256"]
             == protected["CICIDS2017_improved.zip"]["sha256"]
             and acquisition["actual_body_bytes"] == old["archive_check"]["archive_bytes"],
             "ARCHIVE_IDENTITY")
    bindings = []
    for index, (name, binding, profile, file) in enumerate(zip(
            sources, config["expected_inputs"], captured["files"],
            audit["actual_result"]["files"], strict=True), 1):
        member = by_name[name]
        archived = old["release_record_profile"]["files"][index - 1]
        _require(binding == {k: archived[k] for k in ("bytes", "sha256")}, "SOURCE_PROFILE")
        _require(member["crc_read_verified"] is True and
                 binding["bytes"] == member["bytes"] == protected[name]["bytes"] == profile["bytes"]
                 and binding["sha256"] == member["sha256"] == protected[name]["sha256"]
                 == profile["sha256_from_controlled_extraction_log"], "SOURCE_IDENTITY")
        _require(file["file_id"] == f"input_{index}" and profile["rows"] == file["rows"],
                 "SOURCE_ROWS")
        n = profile["rows"]
        _require(profile["timestamp_formats"] == {"ISO_NAIVE_24H": n}
                 and profile["fractional_digit_counts"] == {"6": n}
                 and profile["duration_formats"] == {"integer_text": n}
                 and profile["invalid_timestamp"] == profile["invalid_duration"] == 0
                 and profile["negative_duration"] == 0
                 and 0 <= profile["duration_raw_min"] <= profile["duration_raw_max"] <= 86_400_000_000,
                 "SOURCE_CLOCK_FORMAT")
        bindings.append(dict(name=name, rows=n, duration_raw_max=profile["duration_raw_max"], **binding))
    total = sum(s["bytes"] for s in bindings)
    rows = sum(s["rows"] for s in bindings)
    _require(total == old["extraction"]["total_bytes"] == old["archive_check"]["total_uncompressed_bytes"]
             and rows == captured["total_rows"] == audit["actual_result"]["input_rows"]
             == audit["execution"]["rows"], "SOURCE_TOTALS")
    _require(total <= cli._BUDGET_LIMITS["max_total_source_bytes"]
             and rows <= cli._BUDGET_LIMITS["max_rows"], "CLI_CAPACITY")
    return bindings


def _pairs(items):
    counts = Counter()
    for item in items:
        key = item["label"], item["attempted_category"]
        _require(key not in counts and type(item["rows"]) is int and item["rows"] > 0,
                 "INVALID_LABEL_COUNTS")
        counts[key] = item["rows"]
    return counts


def _vocabulary(config, result):
    fields = config["labels"]
    for key, known in (("normal", csv._NORMAL_LABELS), ("attack", csv._ATTACK_LABELS),
                       ("attempted", csv._ATTEMPTED_LABELS), ("attempted_empty", csv._EMPTY_CATEGORIES),
                       ("attempted_categories", csv._ATTEMPTED_CATEGORIES)):
        _require(tuple(fields[key]) == known, "VOCABULARY")
    counts = _pairs(result["label_category_counts"])
    combined = Counter()
    for source in result["files"]:
        grouped = _pairs(source["label_category_counts"])
        _require(sum(grouped.values()) == source["rows"], "LABEL_ROWS")
        combined.update(grouped)
    _require(counts == combined and not result["label_anomalies"], "LABEL_BREAKDOWN")
    classes = Counter()
    for (label, category), n in counts.items():
        kinds, attempted, attack, error = csv._labels(label, category)
        expected = ("unknown", "normal", "attack") if attempted else (
            ("attack",) * 3 if attack else ("normal",) * 3)
        _require(error is None and kinds == expected, "LABEL_MAPPING")
        classes["attempted" if attempted else kinds[0]] += n
    return len(counts), dict(classes)


def _columns(old, config, result):
    _require(old["all_five_headers_identical"] is True and old["header"] == config["expected_header"]
             and tuple(old["header"]) == csv.EXPECTED_HEADER, "HEADER")
    _require(len(config["numeric_columns"]) == len(csv._NUMERIC_COLUMNS)
             and set(config["numeric_columns"]) == csv._NUMERIC_COLUMNS, "NUMERIC_FIELDS")
    _require(config["time"]["duration_unit"] == "us" and
             config["time"]["formats"] == ["%Y-%m-%d %H:%M:%S.%f"]
             and config["time"]["availability"] == "FLOW_END_PROXY_NOT_VERIFIED_EXPORT_TIME"
             and config["time"]["interpretation"] == "AUTHOR_UTC_US_HYPOTHESIS_NOT_EXACT_RELEASE_GENERATION_BINDING"
             and config["time"]["physical_quantization"] == "UNVERIFIED"
             and result["strict"]["coverage"] == "UNKNOWN_NOT_CERTIFIED",
             "SOURCE_TIME")
    _require(config["feature_order"] == result["candidate"]["feature_order"]
             and tuple(config["feature_order"]) == G13U_FEATURE_NAMES
             and config["candidate_widths"] == {"current": 13, "current_and_history_deviation": 26}
             and config["supported_protocols"] == result["supported_protocols"]
             and config["unresolved_source_protocol"] == result["unresolved_source_protocol"] == 0,
             "INPUT_DEFINITION")
    _require(result["candidate"]["current_width"] == len(G13U_FEATURE_NAMES)
             and result["candidate"]["current_and_history_deviation_width"] == 2 * len(G13U_FEATURE_NAMES),
             "CANDIDATE_WIDTHS")
    _require(minutes.POLICIES == raw.POLICIES == inputs._POLS == ("P_U", "P_B", "P_A"),
             "POLICY_ORDER")
    # Distinct sentinels exercise the column map rather than checking names only.
    probes = dict(fwd_packets="3", bwd_packets="5", fwd_length="101", bwd_length="211",
                  start="2000-01-01 00:00:59.999999", duration="1", label="BENIGN", attempted="-1")
    expected_channels = {"6": "tcp", "17": "udp", "1": "known_other", "0": "unresolved"}
    _require(set(config["columns"]) == set(probes) | {"protocol"}, "COLUMN_MAP")
    channels = Counter()
    for code, n in result["protocol_counts"].items():
        row = dict.fromkeys(csv.EXPECTED_HEADER, "0")
        for key, value in dict(probes, protocol=code).items():
            row[config["columns"][key]] = value
        _require(tuple(row) == csv.EXPECTED_HEADER, "COLUMN_MAP")
        parsed = csv._parse_row(tuple(row.values()), 0, 1, 4096)
        _require(not parsed.reasons and parsed.completion == datetime(2000, 1, 1, 0, 1)
                 and parsed.label_kinds == ("normal",) * 3 and not parsed.attempted,
                 "COMPLETION_PROXY")
        channel = expected_channels[code]
        indicator = tuple(int(channel == key) for key in ("tcp", "udp", "known_other", "unresolved"))
        _require(minutes._features([parsed]) == (1, 3, 5, 101, 211, *indicator, 1e-6, 1e-6, 1e-6, 0),
                 "COLUMN_MAP")
        channels[parsed.protocol_channel] += n
    _require(channels == Counter(result["all_source"]["raw_protocol_channels"]), "PROTOCOL_MAPPING")

def _segments(config, result, resources):
    registration = config["candidate_registration"]
    _require(registration["history_minutes"] == result["candidate"]["history_minutes"] == [15, 30]
             and registration["model_results_seen"] is False
             and registration["label_values_seen_before_registration"] is False,
             "REGISTRATION")
    canonical = [dict(id=s["id"], role=s["role"], start=minute(s["start"]), end=minute(s["end"]))
                 for s in registration["segments"]]
    _require(tuple(s["id"] for s in canonical) == _SCHEDULE, "SEGMENT_ORDER")
    # Only the pure shape parser is called. No filesystem preflight. Placeholders
    # are deliberately relative and cannot be accepted as real source paths.
    shape = dict(version=1, sources=[
        dict(path=f"metadata-only-{n}", bytes=r["bytes"], sha256=r["sha256"])
        for n, r in enumerate(resources)], segments=canonical, budget=cli._BUDGET_LIMITS)
    _, parsed, _ = cli._spec(json.dumps(shape).encode())
    segments = tuple(minutes.ReleaseSegment(*item) for item in parsed)
    stamps, ids, roles, _ = minutes._axis(segments, cli._BUDGET_LIMITS["max_minutes"])
    prepared, ordinals, prepared_roles = inputs._axis(segments)
    _require((stamps, roles) == (prepared, prepared_roles)
             and (stamps, ids, roles, ordinals) == raw._axis(segments), "AXIS_MISMATCH")
    masks = {}
    for policy in minutes.POLICIES:
        rows = result["policies"][policy]["segments"]
        active = []
        for segment, row in zip(segments, rows, strict=True):
            _require((row["id"], row["role"]) == (segment.id, segment.role), "SEGMENT_BINDING")
            start = segment.start
            spans = []
            for interval in row["valid_intervals"]:
                lo, hi = (datetime.fromisoformat(minute(interval[key])) for key in ("start", "end"))
                _require(start <= lo < hi <= segment.end
                         and (hi - lo).total_seconds() == 60 * interval["minutes"], "INTERVAL")
                spans.append((lo, hi))
                start = hi
            valid = [any(lo <= t < hi for lo, hi in spans) for t in stamps if segment.start <= t < segment.end]
            _require(len(valid) == row["calendar_minutes"] and sum(valid) == row["input_valid"], "MASK")
            active.extend(valid)
        masks[policy] = tuple(active)
    _require(len(set(masks.values())) == 1, "LABEL_DEPENDENT_INPUT")
    valid = masks["P_U"]
    # All-true is the neutral argument to the existing causal eligibility
    # function. It checks time and validity ONLY, never classifies a row.
    neutral = (True,) * len(stamps)
    qualified = {h: inputs._eligible(stamps, ordinals, valid, neutral, h) for h in (15, 30)}
    summaries = []
    for i, segment in enumerate(canonical):
        def count(mask):
            return sum(v for v, j in zip(mask, ordinals, strict=True) if j == i)

        h15, h30 = count(qualified[15]), count(qualified[30])
        for policy in minutes.POLICIES:
            row = result["policies"][policy]["segments"][i]
            _require(h15 == row["history"]["15"]["input_valid"]
                     and h30 == row["history"]["30"]["input_valid"] == row["common_input_valid"],
                     "HISTORY_MISMATCH")
        summaries.append(dict(**segment, calendar_minutes=ids.count(segment["id"]),
                              input_valid=count(valid), h15=h15, h30=h30))
    return summaries


def _author(old, audit, author):
    _require(author["schema"] == "C17_IMPROVED_SOURCE_COUNTS_V1"
             and author["audit_sha256_lf"] == PINS["2026-10-23-c17-i1-payload-audit.json"]
             and author["limitations"]["archive_to_generator_binding"] == "UNVERIFIED"
             and author["author_notebook"]["blob"] == "f20f71174c2a7712a9a7dc916bd62820d8910814"
             and author["limitations"]["row_level_equivalence"] == "NOT_CHECKED",
             "AUTHORITY_SCOPE")
    header = author["extractor"]["header"]
    _require(["id", *header, "Attempted Category"] == old["header"], "EXTRACTOR_COLUMNS")
    observations = author["files"]
    rows = label_entries = category_entries = 0
    for name, original, repeated, notebook in zip(
            old["file_id_order"], old["release_record_profile"]["files"],
            audit["actual_result"]["files"], observations, strict=True):
        _require(name == notebook["day"] + ".csv"
                 and original["file_id"] == notebook["file_id"] == repeated["file_id"]
                 and original["rows"] == notebook["rows"] == repeated["rows"],
                 "DAY_BINDING")
        _require(original["labels"] == notebook["labels"] == repeated["source_labels"]
                 and original["attempted_categories"] == notebook["attempted_categories"]
                 == repeated["source_attempted_categories"], "NOTEBOOK_COUNTS")
        joint = _pairs(repeated["label_category_counts"])
        labels, categories = Counter(), Counter()
        for (label, category), n in joint.items():
            labels[label] += n
            categories[category] += n
        _require(dict(labels) == original["labels"] and dict(categories) == original["attempted_categories"],
                 "MARGINAL_COUNTS")
        rows += notebook["rows"]
        label_entries += len(labels)
        category_entries += len(categories)
    observation = dict(day_count=len(observations), label_day_entries=label_entries,
                       attempted_category_day_entries=category_entries, rows=rows,
                       extractor_columns=len(header), release_columns=len(old["header"]),
                       checked="DAILY_MARGINAL_COUNTS_AND_ORDERED_HEADER_MATCH")
    _require(observation == author["comparison"], "SUMMARY")
    return dict(**observation, archive_to_generator_binding="UNVERIFIED",
                row_level_equivalence="NOT_CHECKED", notebook_blob=author["author_notebook"]["blob"])


def _check(old, config, audit, author):
    """Compare historical statements; the pinned reader is the only CLI input."""
    result = audit["actual_result"]
    decision = audit["decision"]
    _require(decision["Data_Gate"] == "BLOCKED" and result["model_common_valid_minutes"] is None
             and all(result[k] == "NOT_RUN" for k in _NOT_RUN)
             and all(result[k] == "NOT_APPROVED" for k in
                     ("final_label_policy", "dataset_adoption", "production_migration"))
             and all(v["value"] is None for v in audit["metrics"].values()), "SCOPE")
    _require(audit["execution"]["status"] == result["status"] == "COMPLETE_AUDIT_ONLY"
             and audit["execution"]["exit_code"] == 0
             and audit["all_protected_bytes_and_hashes_unchanged"] is True
             and result["extraction_receipt_binding"] == "VERIFIED"
             and result["source_sha_binding"] == "VERIFIED_BEFORE_AND_AFTER_AGAINST_READ_ONLY_PROFILE_INDEX"
             and all(decision[k] == "NOT_RUN" for k in (
                 "real_training", "real_scoring", "score_threshold_calibration", "formal_experiments")),
             "AUDIT_COMPLETION")
    config_name = "2026-10-24-c17-g13u-config.json"
    recorded = [item["lf_normalized_sha256"] for item in audit["execution"]["execution_files"]
                if item["path"] == "docs/research/" + config_name]
    _require(recorded == [PINS[config_name]] and old["candidate_registration"]
             == config["candidate_registration"] and config["audit_id"] == result["audit_id"]
             == "C17-I1-G13U" and audit["source_population"] == result["population"]
             == config["population"] == "HASH_BOUND_RELEASED_CSV_RECORDS", "AUDIT_PROFILE")
    resources = _resources(old, config, audit)
    _columns(old, config, result)
    pairs, classes = _vocabulary(config, result)
    segments = _segments(config, result, resources)
    try:
        gate_days.summarize(old, config, result)
    except ValueError:
        raise ProfileError("GATE_DAY_MISMATCH") from None
    summary = dict(
        schema="g13u-static-adapter-preflight-v1",
        scope="PUBLISHED_METADATA_AND_SYNTHETIC_PARSER_PROBES_ONLY",
        gate="BLOCKED", execution_permitted=False,
        source_authentication="NOT_AUTHENTICATED", coverage=result["strict"]["coverage"],
        source_schema=inputs._SOURCE, time_basis=inputs._TIME, clock=config["time"],
        source_bytes=sum(r["bytes"] for r in resources), source_rows=result["input_rows"],
        resources=resources, source_evidence=_author(old, audit, author),
        segments=segments, feature_order=list(G13U_FEATURE_NAMES),
        calendar_minutes=sum(s["calendar_minutes"] for s in segments),
        valid_minutes=sum(s["input_valid"] for s in segments),
        observed_label_category_pairs=pairs, row_classes=classes,
        model_common_valid_minutes=None, operations={k: result[k] for k in _NOT_RUN},
        limitations=["NO_PAYLOAD_ACCESS", "NO_NUMERIC_MATRIX", "NO_REAL_PROFILE_APPROVAL",
                     "NO_RESOURCE_RUN", "NO_DETECTOR_COMPARISON"],
    )
    return summary


REVIEWED_PROFILE_SHA256 = "c1d3714917aebac45a7dac1df164e667b71f95b95d713786d040c42cb5645f87"


def _profile_digest(summary):
    descriptor = json.dumps(summary, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(descriptor.encode()).hexdigest()


def require_reviewed(profile):
    """A stale or locally recomputed non-reference digest is inadmissible."""
    try:
        _require(type(profile) is dict, "PROFILE_MISMATCH")
        descriptor = profile.copy()
        digest = descriptor.pop("profile_sha256")
        _require(type(digest) is str and digest == _profile_digest(descriptor) == REVIEWED_PROFILE_SHA256,
                 "PROFILE_MISMATCH")
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
        raise ProfileError("PROFILE_MISMATCH") from None


def report_and_evidence():
    """Expose the pinned aggregate documents used to compute this summary."""
    evidence = read_evidence()
    summary = _check(*evidence)
    summary["evidence_lf_sha256"] = dict(PINS)
    return dict(summary, profile_sha256=_profile_digest(summary)), evidence


def report():
    return report_and_evidence()[0]


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args:
        print("BLOCKED: no arguments accepted", file=sys.stderr)
        return 2
    try:
        result = report()
    except (OSError, ValueError, KeyError, TypeError, IndexError, OverflowError, RecursionError):
        print("BLOCKED: static evidence mismatch or unavailable", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
