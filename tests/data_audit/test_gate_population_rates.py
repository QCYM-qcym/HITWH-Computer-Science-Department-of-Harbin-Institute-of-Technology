"""Artificial raw issue flags and the eligible-only historical projection."""
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from tests.core.release_minute_package_cases import make_result
from tests.data_audit.test_gate_population import _artificial_population
from tools.data_audit import gate_population as population, gate_profile
from traffic_anomaly._release_minutes import ReleaseSegment
from traffic_anomaly import release_minute_contract as codec


def test_moved_issue_flag_is_rejected_even_with_identical_counts_and_sources():
    minutes, segments, reference = _artificial_population(issues=((0, 32, 0),))
    buckets = list(minutes.bucket_counts)
    assert buckets[32].unused_field_issue_records == 1 and buckets[33].unused_field_issue_records == 0
    buckets[32] = replace(buckets[32], unused_field_issue_records=0)
    buckets[33] = replace(buckets[33], unused_field_issue_records=1)
    moved = replace(minutes, bucket_counts=tuple(buckets))
    assert moved.source_sha256 == minutes.source_sha256
    assert codec.encode_release_minute_package(moved, segments) != codec.encode_release_minute_package(minutes, segments)
    before, after = (population._measure(m, segments) for m in (minutes, moved))
    population._compare(before, reference)
    with pytest.raises(ValueError, match='^GATE_POPULATION_MISMATCH$'):
        population._compare(after, reference)
    assert before != after and population._summarize_measured(before) == population._summarize_measured(after)


@pytest.mark.parametrize('index', [0, 1])
def test_tainted_raw_issue_is_not_an_eligible_count(index):
    minutes, segments, source = _artificial_population(tainted=True, issues=((6, 32, index),))
    b = minutes.bucket_counts[272]
    assert (b.raw_records, b.eligible_records, b.unused_field_issue_records) == (3, 2, 1)
    assert source['all_column_filter_impact']['eligible_records_removed'] == index
    # Both allocations are possible from the raw count alone. Neither is
    # evidence that the registered five valid buckets have been recovered.
    population._compare(population._measure(minutes, segments), source)


def test_two_eligible_issues_in_one_valid_bucket_are_two_rows():
    minutes, segments, source = _artificial_population(issues=((6, 32, 0), (6, 32, 1)))
    impact = source['all_column_filter_impact']
    assert impact['eligible_records_removed'] == 2 and impact['completed_count_changed_buckets'] == 1
    population._compare(population._measure(minutes, segments), source)


@pytest.mark.parametrize('change', ['missing', 'bool', 'float', 'extra'])
def test_sparse_raw_receipt_requires_the_complete_segment_axis_and_integer_counts(change):
    minutes, segments, source = _artificial_population(issues=((0, 32, 0),))
    measured = population._measure(minutes, segments)
    issues = measured['issues']
    if change == 'missing':
        issues.pop(segments[-1].id)
    elif change == 'extra':
        issues['extra'] = {}
    else:
        issues[segments[0].id][minutes.timestamps[32]] = (True if change == 'bool' else 1., 1, 0)
    with pytest.raises(ValueError, match='^GATE_POPULATION_MISMATCH$'):
        population._compare(measured, source)


@pytest.mark.parametrize('issues', [((6, 32, 0), (6, 32, 1)), ((6, 34, 0),)])
def test_tainted_issue_cannot_exceed_eligible_or_excluded_capacity(issues):
    minutes, segments, _ = _artificial_population(tainted=True, issues=issues)
    _, _, source = _artificial_population(issues=() if len(issues) == 2 else issues)
    _, _, reference = _artificial_population(tainted=True)
    reference['all_column_filter_impact'] = source['all_column_filter_impact']
    for name in reference['policies']:
        reference['policies'][name]['segments'][-1]['all_column_filter_impact'] = source['all_column_filter_impact']
    with pytest.raises(ValueError, match='^GATE_POPULATION_MISMATCH$'):
        population._compare(population._measure(minutes, segments), reference)


@pytest.mark.parametrize('policy', [None, 'P_U', 'P_B', 'P_A'])
@pytest.mark.parametrize('mutation', ['missing', 'float', 'moved', 'empty_changed'])
def test_each_historical_impact_is_required(policy, mutation):
    minutes, segments, source = _artificial_population(issues=((0, 32, 0),))
    row = source if policy is None else source['policies'][policy]['segments'][0]
    impact = row['all_column_filter_impact']
    if mutation == 'missing':
        del row['all_column_filter_impact']
    elif mutation == 'float':
        impact['eligible_records_removed'] = 1.0
    elif mutation == 'moved':
        impact['affected_intervals'] = population._intervals(minutes, [33])
    else:
        impact['buckets_becoming_empty'] = 0
    with pytest.raises(ValueError, match='^GATE_POPULATION_MISMATCH$'):
        population._compare(population._measure(minutes, segments), source)


def test_fixed_five_positions_require_exactly_one_raw_flag_on_a_valid_minute():
    # Only the public clock positions are reused. These ten invented minutes
    # deliberately cannot satisfy the external source or seven-segment gate.
    evidence = gate_profile.read_evidence()
    stamps = [datetime(2017, 7, d, h, m) for d, h, m in
              ((3, 19, 5), (3, 19, 35), (3, 19, 50), (5, 14, 4), (6, 13, 0))]
    segments = tuple(ReleaseSegment(str(i), 'test', t, t + timedelta(minutes=2))
                     for i, t in enumerate(stamps))
    rows = []
    for t in stamps:
        for j in range(3):
            value = (t + timedelta(minutes=int(j == 2))).strftime('%Y-%m-%d %H:%M:%S.%f')
            rows.append({'id': str(len(rows)), 'Timestamp': value,
                         'Flow Packets/s': 'Infinity' if not j else '3'})

    minutes = make_result((tuple(rows),), segments)
    population._check_rate_evidence(minutes, evidence)
    with pytest.raises(ValueError, match='^GATE_POPULATION_MISMATCH$'):
        population.verify_population(minutes, segments)
    for changes in (
        {0: {'Flow Packets/s': '3'}},
        {0: {'Flow Packets/s': '3'}, 2: {'Flow Packets/s': 'Infinity'}},
        {1: {'Flow Packets/s': 'Infinity'}},
        {2: {'Flow Packets/s': 'Infinity', 'Total Fwd Packet': '0.5'}},
        {0: {'Total Fwd Packet': '0.5'}},
    ):
        altered = tuple(dict(r, **changes.get(i, {})) for i, r in enumerate(rows))
        with pytest.raises(ValueError, match='^GATE_POPULATION_MISMATCH$'):
            population._check_rate_evidence(make_result((altered,), segments), evidence)
    del evidence[2]['actual_result']['all_column_filter_impact']
    with pytest.raises(ValueError, match='^GATE_RATE_MISMATCH$'):
        population._check_rate_evidence(minutes, evidence)
