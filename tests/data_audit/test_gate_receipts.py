"""Artificial full91 pass case and failures for the pinned audit boundary."""
from dataclasses import asdict, replace
from datetime import timedelta
from hashlib import sha256
import json
from pathlib import Path

import pytest

from tests.core.test_release_disk import MINUTE, T, encoded, execute, row, segment
from tools.data_audit import gate_profile, gate_receipts as gate
from traffic_anomaly._release_file_reader import ReleaseFileReceipt
from traffic_anomaly.release_minute_contract import decode_release_minute_package, encode_release_minute_package


@pytest.fixture(scope='module')
def sample(tmp_path_factory):
    # Seven two-minute segments; the first three belong to a single file.
    roles = ('train', 'validation', 'calibration') + ('test',) * 4
    segments = tuple(segment(f'art-{i}', role, T + 2 * i * MINUTE, 2) for i, role in enumerate(roles))

    def invented(i, minute, **kwargs):
        stamp = (T + minute * MINUTE).strftime('%Y-%m-%d %H:%M:%S.%f')
        return row(i, Timestamp=stamp, **kwargs)

    populations = [[] for _ in range(5)]
    for k in range(14):
        populations[max(0, k // 2 - 2)].append(invented(k, k))
    # One cross-boundary completion taints minute 2. Its normal companion
    # is still eligible in the global accounting. Another record falls outside.
    populations[0].append(invented(14, 1, **{'Flow Duration': '60000000'}))
    populations[1].append(invented(15, 6, Protocol='0', Label='Portscan'))
    populations[3].append(invented(16, 10, Label='Botnet - Attempted', **{'Attempted Category': '0'}))
    populations[4].append(invented(17, 14, Protocol='0'))
    result = execute(tmp_path_factory.mktemp('receipts'), populations, segments)
    files = tuple(ReleaseFileReceipt(i, len(encoded(rows)), sha256(encoded(rows)).hexdigest(), len(rows))
                  for i, rows in enumerate(populations))
    expected = gate._Expected(
        profile_sha256='a' * 64, files=files, segments=segments,
        calendar_minutes=14, valid_minutes=13, eligible_records=16, excluded_records=2,
        outside_records=1, cross_partition_records=1,
        raw_channels=dict(tcp=16, udp=0, known_other=0, unresolved=2, excluded_protocol=0),
        eligible_channels=dict(tcp=15, udp=0, known_other=0, unresolved=1),
        row_classes=dict(normal=16, attack=1, attempted=1))
    return result, segments, expected


def test_pinned_evidence_agrees_with_prior_audits():
    expected = gate._expected(*gate_profile.report_and_evidence())
    assert expected.profile_sha256 == gate_profile.REVIEWED_PROFILE_SHA256
    assert [(s.source_bytes, s.logical_rows) for s in expected.files] == [
        (207875155, 371624), (178397720, 322078), (291290505, 496641),
        (189519159, 362076), (285188226, 547557)]
    assert len(expected.segments) == 7
    assert (expected.calendar_minutes, expected.valid_minutes) == (2439, 2429)
    assert expected.excluded_records == expected.cross_partition_records + expected.outside_records == 4587
    assert expected.eligible_records == 2095389
    assert expected.raw_channels['unresolved'] == 1510
    assert expected.eligible_channels['unresolved'] == 1498


def test_historical_digest_rejects_altered_claims():
    profile, evidence = gate_profile.report_and_evidence()
    profile['resources'][0]['rows'] += 1
    with pytest.raises(ValueError, match='^PROFILE_MISMATCH$'):
        gate._expected(profile, evidence)


def test_artificial_pass_does_not_reread_files_or_grant_execution(sample, monkeypatch):
    result, segments, expected = sample
    decoded = decode_release_minute_package(dict(encode_release_minute_package(result.minutes, segments)))

    def forbidden(*args, **kwargs):
        pytest.fail('the in-memory check opened a file')

    with monkeypatch.context() as guard:
        guard.setattr(Path, 'open', forbidden)
        guard.setattr('builtins.open', forbidden)
        report = gate._verify_receipts(result, segments, expected)
    assert report['raw_identity'] == asdict(decoded.identity)
    assert report['source_count'] == 5 and report['source_rows'] == 18
    assert report['source_bytes'] == sum(r.source_bytes for r in expected.files)
    assert report['resources']['cleanup_status'] == 'CLEANED'
    assert report['resources']['source_content_open_count'] == 5
    assert report['resources']['observed_database_high_water_bytes'] >= result.resources.database_bytes_at_close
    assert report['eligible_records'] == 16 and report['excluded_records'] == 2
    assert report['outside_records'] == report['cross_partition_records'] == 1
    assert report['unresolved_records'] == 2 and report['eligible_unresolved_records'] == 1
    assert report['gate'] == 'BLOCKED' and report['execution_permitted'] is False
    assert report['source_authentication'] == 'NOT_AUTHENTICATED'
    assert 'invented-' not in json.dumps(report, allow_nan=False)


def test_public_entry_is_pinned_to_real_metadata_only(sample, monkeypatch):
    result, segments, _ = sample
    reads = []
    read = Path.open

    def guarded(path, *args, **kwargs):
        assert path.parent == gate_profile.ROOT and path.name in gate_profile.PINS
        reads.append(path.name)
        return read(path, *args, **kwargs)

    with monkeypatch.context() as guard:
        guard.setattr(Path, 'open', guarded)
        with pytest.raises(ValueError, match='^RECEIPT_MISMATCH$'):
            gate.verify_receipts(result, segments)
    assert sorted(reads) == sorted(gate_profile.PINS)


@pytest.mark.parametrize('change', [
    dict(source_content_open_count=6), dict(logical_rows=17), dict(source_bytes_consumed=1),
    dict(raw_read_count=1), dict(raw_read_count=True), dict(elapsed_seconds=float('nan')),
    dict(elapsed_seconds=-1.), dict(source_authentication='VERIFIED'),
])
def test_reader_receipt_changes_are_rejected(sample, change):
    result, segments, expected = sample
    reader = replace(result.resources.reader_receipts, **change)
    changed = replace(result, resources=replace(result.resources, reader_receipts=reader))
    with pytest.raises(ValueError):
        gate._verify_receipts(changed, segments, expected)


@pytest.mark.parametrize('case', ['counter', 'order', 'digest', 'bytes', 'ordinal', 'missing', 'bool'])
def test_ordered_manifest_matching_is_not_just_a_grand_total(sample, case):
    result, segments, expected = sample
    items = list(result.resources.reader_receipts.sources)
    if case == 'counter':
        items[0] = replace(items[0], logical_rows=items[0].logical_rows - 1)
        items[1] = replace(items[1], logical_rows=items[1].logical_rows + 1)
    elif case == 'order':
        items[1], items[2] = items[2], items[1]
    elif case == 'missing':
        items.pop()
    else:
        field = {'digest': dict(source_sha256='c' * 64), 'bytes': dict(source_bytes=99),
                 'ordinal': dict(source_ordinal=2), 'bool': dict(source_ordinal=True)}[case]
        items[1] = replace(items[1], **field)
    reader = replace(result.resources.reader_receipts, sources=tuple(items))
    changed = replace(result, resources=replace(result.resources, reader_receipts=reader))
    with pytest.raises(ValueError):
        gate._verify_receipts(changed, segments, expected)


@pytest.mark.parametrize('change', [
    dict(cleanup_status='private'), dict(observed_database_high_water_bytes=0),
    dict(database_bytes_at_close=4097), dict(observed_database_high_water_bytes=2**31 + 4096),
    dict(unique_fingerprints=17), dict(cross_file_duplicate_groups=1), dict(elapsed_seconds=1800.),
    dict(elapsed_seconds=float('inf')), dict(elapsed_seconds=False),
    dict(query_plan=('TEMP B-TREE duration_order',)), dict(query_plan=('SCAN records',)),
    dict(query_plan=('SORT duration_order',)), dict(query_plan=()), dict(sqlite_version=''),
])
def test_resources_must_be_bounded_and_cleanup_completed(sample, change):
    result, segments, expected = sample
    changed = replace(result, resources=replace(result.resources, **change))
    with pytest.raises(ValueError):
        gate._verify_receipts(changed, segments, expected)


def test_source_reference_not_replaceable_by_self_consistent_package(sample):
    result, segments, expected = sample
    fake = replace(result.minutes, source_sha256=('b' * 64, *result.minutes.source_sha256[1:]))
    # The codec permits other source identities. The audit binding must not.
    decode_release_minute_package(dict(encode_release_minute_package(fake, segments)))
    with pytest.raises(ValueError):
        gate._verify_receipts(replace(result, minutes=fake), segments, expected)


def test_segment_dates_are_not_replaceable_by_same_length(sample):
    result, segments, expected = sample
    modified = tuple(replace(s, start=s.start + timedelta(days=1), end=s.end + timedelta(days=1))
                     for s in segments)
    with pytest.raises(ValueError):
        gate._verify_receipts(result, segments, replace(expected, segments=modified))


@pytest.mark.parametrize('change', [
    dict(valid_minutes=14), dict(eligible_records=15, excluded_records=3),
    dict(outside_records=0, cross_partition_records=2),
    dict(raw_channels=dict(tcp=15, udp=0, known_other=0, unresolved=3, excluded_protocol=0)),
    dict(eligible_channels=dict(tcp=14, udp=0, known_other=0, unresolved=2)),
    dict(row_classes=dict(normal=15, attack=2, attempted=1)),
])
def test_exclusions_and_unresolved_channel_are_independently_bound(sample, change):
    result, segments, expected = sample
    with pytest.raises(ValueError):
        gate._verify_receipts(result, segments, replace(expected, **change))


def test_public_failure_uses_safe_constant_without_arbitrary_detail(sample, monkeypatch):
    def broken():
        raise OSError('private source pathname')

    monkeypatch.setattr(gate_profile, 'report_and_evidence', broken)
    with pytest.raises(ValueError, match='^RECEIPT_MISMATCH$') as error:
        gate.verify_receipts(*sample[:2])
    assert error.value.__suppress_context__
