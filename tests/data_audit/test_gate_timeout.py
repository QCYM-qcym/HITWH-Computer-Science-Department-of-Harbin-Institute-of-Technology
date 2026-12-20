"""Projection of the checked-in aggregates and tiny synthetic stream counterexamples."""
from itertools import combinations
import json

import pytest

from tools.data_audit import gate_profile, gate_timeout


@pytest.fixture
def case():
    i1, _, newer, _ = gate_profile.read_evidence()
    return i1, newer['actual_result']


def _reject(case):
    with pytest.raises(ValueError, match='^GATE_TIMEOUT_MISMATCH$') as error:
        gate_timeout.bounds(*case)
    assert error.value.__suppress_context__


def test_day_caps_cross_file_intersection_and_distinct_tail_conservation(case):
    report = gate_timeout.bounds(*case)
    assert (report['timeout_min_us'], report['timeout_max_us']) == (119_999_998, 123_991_491)
    assert report['rows'] == 1510 and report['tail_max'] == 56
    assert report['later_trigger_min'] == 1454 and report['reference_rows'] == 1184
    assert report['reference_later_min'] == 1179
    assert report['hidden_between_max'] == 42 and report['direct_pair_min'] == 1137
    days = report['days']
    assert [d['day'] for d in days] == [f'2017-07-0{i}' for i in range(3, 8)]
    for field, values in [
        ('rows', [305, 311, 318, 281, 295]),
        ('reference_rows', [235, 235, 246, 235, 233]),
        ('tail_max', [11, 10, 10, 13, 12]),
        ('later_trigger_min', [294, 301, 308, 268, 283]),
        ('hidden_between_max', [8, 9, 8, 8, 9]),
        ('direct_pair_min', [226, 225, 237, 226, 223]),
        ('timeout_max_us', [124511769, 124810440, 123991491, 124512920, 124873544]),
    ]:
        assert [d[field] for d in days] == values
    wed = days[2]
    assert wed['span_us'] == 30_452_472_877
    assert wed['capped_span_us'] == 30_377_915_627
    assert wed['start_only_max_us'] == 124_295_806
    assert all(d['reference_later_min'] == d['reference_rows'] - 1 for d in days)
    assert sum(d['tail_max'] for d in days[1:]) == 45
    assert 'sha256' not in json.dumps(report, allow_nan=False)


def test_strict_trigger_and_interior_missing_start_bound_exhaustive():
    # Every integer schedule starts at 0. Only the endpoints must survive.
    checked = 0
    for span in range(2, 11):
        for timeout in range(1, span):
            for size in range(2, span+2):
                for inner in combinations(range(1, span), size-2):
                    starts = (0, *inner, span)
                    if any(y-x <= timeout for x, y in zip(starts, starts[1:])):
                        continue
                    for n in range(2, size+1):
                        upper, hidden, direct = gate_timeout._limits(span, n, timeout)
                        assert timeout <= upper and upper*(n-1) < span
                        assert (upper+2)*(n-1) > span
                        assert hidden >= size-n
                        for seen in combinations(range(1, size-1), n-2):
                            indices = (0, *seen, size-1)
                            actual = sum(j-i == 1 for i,j in zip(indices, indices[1:]))
                            assert 0 <= direct <= actual
                            checked += 1
    assert checked > 200


def test_missing_starts_and_key_resets_defeat_stronger_claims():
    # At T=2, the two kept starts 0 and 6 need not be adjacent. 3 may be missing.
    assert gate_timeout._limits(6, 2, 2) == (5, 1, 0)
    # Independent generators can both open a key at t=0. If their results
    # are concatenated there is no single-stream witness for these starts.
    with pytest.raises(ValueError):
        gate_timeout._limits(0, 2, 2)
    # The time between starts may be >T even if their last packets are
    # only 2 us apart. This is neither an export delay nor a packet gap.
    start1, last1, start2, last2 = 0, 120_000_000, 120_000_001, 120_000_002
    assert start2-start1 > 120_000_000 and last2-last1 == 2


def test_same_projection_accepts_several_timeouts(case):
    # Equal-spaced starts satisfy every *span* inequality at both settings.
    # This is not a reconstruction of hourly counts, labels or real rows.
    for d in gate_timeout.bounds(*case)['days']:
        for timeout in (120_000_000, 123_991_491):
            starts = [i*(timeout + 1) for i in range(d['reference_rows'])]
            assert d['duration_max_us'] <= timeout
            assert starts[-1] <= d['capped_span_us']
            assert all(y-x > timeout for x, y in zip(starts, starts[1:]))


@pytest.mark.parametrize('maximum', [120_000_000, 121_000_000, 123_991_491, 123_991_492])
def test_synthetic_maximum_is_not_capped_at_the_documented_default(case, maximum):
    i1, _ = case
    clock = i1['time_only_label_blind_profile']['files'][2]
    clock['duration_raw_max'] = maximum
    clock['duration_long_counts'].update(ge_120s_under_us=1, gt_120s_under_us=int(maximum > 120_000_000))
    if maximum > 123_991_491:
        _reject(case)
    else:
        assert gate_timeout.bounds(*case)['timeout_min_us'] == maximum


def test_reference_is_one_id_even_when_same_keys_are_absent_elsewhere(case):
    i1, _ = case
    row = i1['protocol0_investigation']['reference_identity_orientation_crosscheck']['files'][2]
    # 72 other rows cannot all belong to the reference ID.
    row.update(distinct_protocol0_flow_id_hashes=1, distinct_protocol0_directional_endpoint_pair_hashes=1)
    _reject(case)


def test_declared_subset_of_long_durations_cannot_exceed_total(case):
    i1, _ = case
    clock = i1['time_only_label_blind_profile']['files'][2]
    clock['duration_raw_max'] = 121_000_000
    clock['duration_long_counts'].update(ge_120s_under_us=1, gt_120s_under_us=2)
    _reject(case)


@pytest.mark.parametrize('mismatch', ['final_hit', 'long_duration', 'total_minutes', 'alias'])
def test_overlap_of_two_clock_aggregates_and_seven_segment_axes(case, mismatch):
    i1, g = case
    clock = i1['time_only_label_blind_profile']['files'][2]
    if mismatch == 'final_hit':
        # Move a whole three-minute occupied run without changing any size.
        run = g['unresolved']['segments'][4]['occupied_intervals'][-1]
        run.update(start='2017-07-05 20:07:00.000000', end='2017-07-05 20:10:00.000000')
    elif mismatch == 'long_duration':
        clock['duration_long_counts']['gt_120s_under_us'] = 1
    elif mismatch == 'total_minutes':
        clock['occupied_completion_minutes_under_us'] -= 1
    else:
        i1['file_id_order'][2] = clock['file'] = 'other.csv'
        i1['protocol0_investigation']['reference_identity_orientation_crosscheck']['files'][2]['file'] = 'other.csv'
    _reject(case)


@pytest.mark.parametrize('field,bad', [
    ('protocol0_rows', 317), ('exact_public_reference_id', False),
    ('reverse_public_reference_id', 246.), ('unordered_public_reference_endpoints', 245),
    ('reverse_public_reference_endpoint_direction', 245),
    ('flow_id_matches_record_endpoint_direction', 317),
    ('flow_id_matches_record_reverse_endpoint_direction', 1),
])
def test_reference_id_requires_all_direction_checks(case, field, bad):
    i1, _ = case
    i1['protocol0_investigation']['reference_identity_orientation_crosscheck']['files'][2]['counts'][field] = bad
    _reject(case)


@pytest.mark.parametrize('field,bad', [
    ('invalid_duration', False), ('negative_duration', 1), ('duration_raw_max', 119999998.),
    ('duration_raw_max', 124000000), ('min_start', '2017-07-05 11:42:42.084373'),
    ('max_start', '2017-07-05 20:10:14.557249+00:00'),
    ('max_end_under_us', '2017-07-06 00:00:00.000000'),
    ('fractional_digit_counts', {'3':496641}), ('invalid_timestamp', 1),
])
def test_no_partial_or_inexact_clock(case, field, bad):
    i1, _ = case
    i1['time_only_label_blind_profile']['files'][2][field] = bad
    _reject(case)


@pytest.mark.parametrize('change', [
    'foreign', 'reorder', 'extra', 'no_ports', 'key_counts', 'keys_too_many',
    'underreport', 'bad_day', 'misplaced', 'gap', 'hour', 'unknown_clock', 'private',
])
def test_incomplete_or_contradictory_evidence(case, change):
    i1, g = case
    source = g['unresolved']['all_source']
    study = i1['protocol0_investigation']
    ids = study['reference_identity_orientation_crosscheck']
    if change == 'foreign':
        case = (None, g)
    elif change == 'reorder':
        ids['files'].reverse()
    elif change == 'extra':
        g['files'].append(g['files'][0])
    elif change == 'no_ports':
        study['totals']['both_ports_zero'] -= 1
    elif change == 'key_counts':
        ids['files'][0]['distinct_protocol0_flow_id_hashes'] -= 1
    elif change == 'keys_too_many':
        ids['files'][0].update(distinct_protocol0_flow_id_hashes=99,
                               distinct_protocol0_directional_endpoint_pair_hashes=99)
    elif change == 'underreport':
        g['files'][2]['protocol_counts']['0'] -= 1
    elif change == 'bad_day':
        source['original_source_clock_day_counts']['2017-07-05'] -= 1
    elif change == 'misplaced':
        source['unplaced_records'] = 1
    elif change == 'gap':
        source['occupied_intervals'][-1]['minutes'] = True
    elif change == 'hour':
        source['original_source_clock_hour_counts']['11'] -= 1
    elif change == 'unknown_clock':
        g['unplaced_invalid_rows'] = 1
    else:
        ids['source_identity_values_or_hashes_exported'] = True
    _reject(case)
