"""Exercise the public path using an explicitly substituted test double.

Nothing here satisfies the pinned release identity. Test global counters
separately. For the ordering check, keep the codec, aggregate projection
and mixed check active. The registered axis and report are test doubles.
"""
from dataclasses import replace

import pytest

from tests.data_audit.test_gate_population import _artificial_population
from tools.data_audit import gate_population as population, gate_profile, gate_receipts
from traffic_anomaly import release_minute_contract as codec


@pytest.fixture(scope='module')
def example():
    return _artificial_population(mixed=True, extra_attempted=(3, 34, 0))


def test_reuse_whole_axis_counters_without_a_disk_receipt():
    from tests.core.release_minute_package_cases import make_result
    from tests.core.test_release_disk import MINUTE, T, segment

    parts = tuple(segment('art-' + str(i), role, T + 2 * i * MINUTE, 2)
                  for i, role in enumerate(('train', 'validation', 'calibration') + ('test',) * 4))

    def row(k, **values):
        t = (T + k * MINUTE).strftime('%Y-%m-%d %H:%M:%S.%f')
        return dict(id=str(k), Timestamp=t, **values)

    groups = [[row(i), row(i + 1)] for i in range(0, 14, 2)]
    groups[0].append(row(1, **{'Flow Duration': '60000000'}))
    groups[-1].append(row(14))
    rows = (tuple(groups[0] + groups[1] + groups[2]), *map(tuple, groups[3:]))
    minutes = make_result(rows, parts)
    package = codec.decode_release_minute_package(dict(codec.encode_release_minute_package(minutes, parts)))
    files = tuple(gate_receipts.reader.ReleaseFileReceipt(i, size, digest, len(rows[i]))
                  for i, (size, digest) in enumerate(zip(minutes.source_bytes, minutes.source_sha256, strict=True)))
    expected = gate_receipts._Expected(
        profile_sha256='a' * 64, files=files, segments=parts,
        calendar_minutes=14, valid_minutes=13, eligible_records=14, excluded_records=2,
        outside_records=1, cross_partition_records=1,
        raw_channels=dict(tcp=16, udp=0, known_other=0, unresolved=0, excluded_protocol=0),
        eligible_channels=dict(tcp=14, udp=0, known_other=0, unresolved=0),
        row_classes=dict(normal=16, attack=0, attempted=0))
    gate_receipts._verify_axis(package, expected)
    for change in (dict(cross_partition_records=0), dict(valid_minutes=14),
                   dict(files=(replace(files[0], logical_rows=9), *files[1:])),
                   dict(segments=parts[::-1]), dict(outside_records=0),
                   dict(row_classes=dict(normal=15, attack=1, attempted=0))):
        with pytest.raises(ValueError, match='^RECEIPT_MISMATCH$'):
            gate_receipts._verify_axis(package, replace(expected, **change))


@pytest.mark.parametrize('at', ['axis', 'rates', 'mixed', 'cross', 'conditions', 'zero', 'summary', None])
def test_population_rechecks_decoded_axis_and_stops_on_first_failure(monkeypatch, example, at):
    from tools.data_audit import gate_population_cross, gate_population_mixed, gate_population_zero, gate_zero

    minutes, segments, reference = example
    profile, evidence = gate_profile.report_and_evidence()
    expected = gate_receipts._expected(profile, evidence)
    audit = dict(actual_result=reference)
    evidence = (*evidence[:2], audit, *evidence[3:])
    summary = population._summarize_measured(population._measure(minutes, segments))
    calls = []

    def record(name):
        calls.append(name)
        if at == name:
            raise ValueError('private value')

    def axis(package, baseline):
        assert package.minutes == minutes and package.minutes is not minutes
        assert package.segments == segments and baseline is expected
        record('axis')

    def rates(observed, docs):
        assert observed == minutes and observed is not minutes and docs is evidence
        record('rates')

    original = gate_population_mixed.verify

    def mixed(observed, parts, published):
        assert observed == minutes and observed is not minutes and parts == segments and published is reference
        original(observed, parts, published)
        record('mixed')

    def cross(observed, parts, pinned):
        assert observed == minutes and observed is not minutes and parts == segments
        assert pinned == gate_profile.REVIEWED_PROFILE_SHA256
        record('cross')

    def conditions(docs):
        assert docs is evidence
        record('conditions')

    def zero(observed, parts, docs):
        assert observed == minutes and observed is not minutes and parts == segments and docs is evidence
        record('zero')

    def summarized(document):
        assert document is audit
        record('summary')
        return summary

    monkeypatch.setattr(gate_profile, 'report_and_evidence', lambda: (profile, evidence))
    monkeypatch.setattr(gate_receipts, '_expected', lambda p, docs: expected)
    monkeypatch.setattr(gate_receipts, '_verify_axis', axis)
    monkeypatch.setattr(population, '_check_rate_evidence', rates)
    monkeypatch.setattr(gate_population_mixed, 'verify', mixed)
    monkeypatch.setattr(gate_population_cross, 'verify', cross)
    monkeypatch.setattr(population, '_summary', summarized)
    monkeypatch.setattr(gate_zero, 'conditions', conditions)
    monkeypatch.setattr(gate_population_zero, 'verify', zero)
    order = ['axis', 'rates', 'mixed', 'cross', 'conditions', 'zero', 'summary']
    if at is None:
        report = population.verify_population(minutes, segments)
        assert report['policies'] == summary and report['gate'] == 'BLOCKED'
        assert report['execution_permitted'] is False and report['model_common_valid_minutes'] is None
        assert report['scope'] == 'PUBLISHED_AGGREGATES_ONLY'
        assert calls == order
    else:
        with pytest.raises(ValueError, match='^GATE_POPULATION_MISMATCH$') as error:
            population.verify_population(minutes, segments)
        assert error.value.__suppress_context__ and calls == order[:order.index(at) + 1]
