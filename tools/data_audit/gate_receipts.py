"""Cross-check in-memory disk receipts with the reviewed G13U evidence.

No locations, caller-selected baselines or execution switches. Matching the
recorded byte identities is an internal consistency check. It cannot prove
that a file was opened, its provenance, or the authenticity of a producer.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
import math

from traffic_anomaly import _release_disk as disk
from traffic_anomaly import _release_file_reader as reader
from traffic_anomaly import release_minute_contract as raw
from traffic_anomaly._release_minutes import ReleaseSegment
from traffic_anomaly.release_minute_cli import _BUDGET_LIMITS

from . import gate_profile


@dataclass(frozen=True)
class _Expected:
    profile_sha256: str
    files: tuple[reader.ReleaseFileReceipt, ...]
    segments: tuple[ReleaseSegment, ...]
    calendar_minutes: int
    valid_minutes: int
    eligible_records: int
    excluded_records: int
    outside_records: int
    cross_partition_records: int
    raw_channels: dict
    eligible_channels: dict
    row_classes: dict


def _require(condition, code='RECEIPT_MISMATCH'):
    if not condition:
        raise ValueError(code)


def _expected(profile, evidence):
    gate_profile.require_reviewed(profile)
    digest = profile['profile_sha256']
    old, _, audit, _ = evidence
    result = audit['actual_result']
    global_counts = result['all_source']
    reasons = result['flow_reasons']
    # The zero duplicate and anomaly counts make the three class totals
    # and the two exclusion reasons exhaustive for this specific release.
    _require(old['release_record_profile']['duplicates'] == dict(
        unique_rows=profile['source_rows'], groups=0, rows_in_groups=0, cross_file_groups=0)
        and result['unplaced_invalid_rows'] == 0 and not result['label_anomalies']
        and set(reasons) == {'cross_partition', 'outside_candidate_ranges'}
        and sum(reasons.values()) == global_counts['excluded_records']
        and profile['source_rows'] == global_counts['raw_records']
        == global_counts['eligible_completed_records'] + global_counts['excluded_records'],
        'PROFILE_MISMATCH')
    files = tuple(reader.ReleaseFileReceipt(i, r['bytes'], r['sha256'], r['rows'])
                  for i, r in enumerate(profile['resources']))
    segments = tuple(ReleaseSegment(s['id'], s['role'], datetime.fromisoformat(s['start']),
                                    datetime.fromisoformat(s['end'])) for s in profile['segments'])
    return _Expected(digest, files, segments, profile['calendar_minutes'], profile['valid_minutes'],
                     global_counts['eligible_completed_records'], global_counts['excluded_records'],
                     reasons['outside_candidate_ranges'], reasons['cross_partition'],
                     global_counts['raw_protocol_channels'], global_counts['eligible_protocol_channels'],
                     profile['row_classes'])


def _resources(resources, files):
    _require(type(resources) is disk.ReleaseDiskResourceReport)
    receipts = resources.reader_receipts
    _require(type(receipts) is reader.ReleaseReadReceipts
             and type(receipts.sources) is tuple and len(receipts.sources) == len(files) == 5)
    for actual, wanted in zip(receipts.sources, files, strict=True):
        _require(type(actual) is reader.ReleaseFileReceipt
                 and type(actual.source_ordinal) is int and type(actual.source_bytes) is int
                 and type(actual.source_sha256) is str and type(actual.logical_rows) is int
                 and actual == wanted)
    size = sum(r.source_bytes for r in files)
    rows = sum(r.logical_rows for r in files)
    _require(type(receipts.source_authentication) is str and receipts.source_authentication == 'NOT_AUTHENTICATED'
             and type(resources.cleanup_status) is str and resources.cleanup_status == 'CLEANED')
    _require(raw._same((receipts.source_content_open_count, receipts.source_bytes_consumed,
                        receipts.logical_rows, resources.unique_fingerprints,
                        resources.cross_file_duplicate_groups), (5, size, rows, rows, 0)))
    # At least one EOF probe per source in addition to the bounded raw reads.
    chunk = reader._CHUNK_BYTES
    minimum = sum((r.source_bytes + chunk - 1) // chunk + 1 for r in files)
    _require(type(receipts.raw_read_count) is int and receipts.raw_read_count >= minimum)
    # Match the adapter's duration-order check without executing a new query.
    plan = resources.query_plan
    _require(type(resources.sqlite_version) is str and resources.sqlite_version
             and type(plan) is tuple and all(type(item) is str for item in plan)
             and any('duration_order' in item for item in plan)
             and not any('TEMP B-TREE' in item.upper() or 'SORT' in item.upper() for item in plan))
    for seconds in (receipts.elapsed_seconds, resources.elapsed_seconds):
        _require(type(seconds) is float and math.isfinite(seconds))
    final = resources.database_bytes_at_close
    peak = resources.observed_database_high_water_bytes
    _require(type(final) is int and type(peak) is int and 0 < final <= peak
             and final % disk._PAGE_SIZE == peak % disk._PAGE_SIZE == 0)
    # These are engineering ceilings. A distinct, approved run budget is
    # unavailable in this receipt. High water is sampled, not a process cap.
    disk._validate_budget(disk.ReleaseDiskBudget(size, rows, max(65536, peak),
                                                _BUDGET_LIMITS['max_elapsed_seconds']))
    _require(0 <= receipts.elapsed_seconds <= resources.elapsed_seconds < _BUDGET_LIMITS['max_elapsed_seconds'])
    return size, rows, dict(
        source_content_open_count=receipts.source_content_open_count,
        database_bytes_at_close=final, observed_database_high_water_bytes=peak,
        elapsed_seconds=resources.elapsed_seconds, cleanup_status=resources.cleanup_status)


def _verify_axis(package, expected):
    """Match one codec-validated minute axis, also when checked independently of disk I/O."""
    _require(len(package.segments) == len(expected.segments) == 7 and package.segments == expected.segments)
    rows = sum(f.logical_rows for f in expected.files)
    m = package.minutes
    _require(m.source_bytes == tuple(r.source_bytes for r in expected.files)
             and m.source_sha256 == tuple(r.source_sha256 for r in expected.files)
             and len(m.timestamps) == expected.calendar_minutes
             and sum(m.source_valid) == expected.valid_minutes)
    # A tainted bucket can still contain eligible records. Compare global
    # counters, never the visible first column of valid minutes.
    _require(m.raw_records == rows and m.eligible_records == expected.eligible_records
             and m.excluded_records == expected.excluded_records
             and m.outside_records == expected.outside_records
             and m.unplaced_invalid_rows == m.duplicate_groups == 0)
    reasons = {key: n for key, n in m.reason_counts if n}
    _require(reasons == dict(outside_registered_minutes=expected.outside_records,
                             cross_partition=expected.cross_partition_records))
    channels, eligible = dict(m.raw_protocol_counts), dict(m.eligible_protocol_counts)
    _require(channels == expected.raw_channels and eligible == expected.eligible_channels)
    normal, attack, attempted = (expected.row_classes[k] for k in ('normal', 'attack', 'attempted'))
    _require(not any(n for _, n in m.label_anomaly_counts) and m.label_kind_counts == (
        (normal, attack, attempted), (normal + attempted, attack, 0), (normal, attack + attempted, 0)))


def _verify_receipts(disk_result, segments, expected):
    _require(type(disk_result) is disk.ReleaseDiskResult and type(segments) is tuple
             and len(segments) == len(expected.segments) == 7 and segments == expected.segments)
    size, rows, resources = _resources(disk_result.resources, expected.files)
    # Reuse the canonical encoder + decoder to validate the complete axis,
    # all counters, the 13 features, source references and raw package identity.
    members = dict(raw.encode_release_minute_package(disk_result.minutes, segments))
    package = raw.decode_release_minute_package(members)
    _verify_axis(package, expected)
    m = package.minutes
    return dict(scope='HISTORICAL_RELEASE_RECEIPT_CONSISTENCY_ONLY', gate='BLOCKED',
                execution_permitted=False, source_authentication=m.source_authentication,
                time_basis=m.time_basis, profile_sha256=expected.profile_sha256,
                raw_identity=asdict(package.identity), source_count=len(expected.files), resources=resources,
                source_bytes=size, source_rows=rows, calendar_minutes=len(m.timestamps),
                valid_minutes=sum(m.source_valid), eligible_records=m.eligible_records,
                excluded_records=m.excluded_records, outside_records=m.outside_records,
                cross_partition_records=dict(m.reason_counts)['cross_partition'],
                unresolved_records=dict(m.raw_protocol_counts)['unresolved'],
                eligible_unresolved_records=dict(m.eligible_protocol_counts)['unresolved'])


def verify_receipts(disk_result: disk.ReleaseDiskResult, segments: tuple[ReleaseSegment, ...]) -> dict:
    """Check only the pinned population. No file paths or runtime authorization."""
    try:
        expected = _expected(*gate_profile.report_and_evidence())
        return _verify_receipts(disk_result, segments, expected)
    except Exception:
        raise ValueError('RECEIPT_MISMATCH') from None
