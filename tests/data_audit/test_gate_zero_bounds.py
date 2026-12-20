"""Published aggregates and tiny artificial integer allocations only."""
from collections import Counter
from copy import deepcopy
from datetime import datetime, timedelta
from itertools import combinations_with_replacement, permutations
import json

import pytest

from tools.data_audit import gate_cross, gate_profile, gate_zero_bounds as bounds


@pytest.fixture(scope='module')
def inputs():
    return gate_profile.read_evidence()[2]['actual_result'], gate_cross.load_report()


def test_registered_counts_are_necessary_row_bounds(inputs):
    before = deepcopy(inputs)
    report = bounds.summarize(*inputs)
    assert before == inputs
    assert json.loads(json.dumps(report, allow_nan=False)) == report
    assert report['scope'] == 'NECESSARY_COUNT_BOUNDS_ONLY'
    assert [s['valid'] for s in report['segments']] == [
        [120, 120], [73, 73], [105, 105], [306, 309], [313, 315], [270, 273], [291, 293]]
    assert [s['common'] for s in report['segments']] == [
        [90, 96], [53, 57], [88, 89], [276, 284], [294, 296], [251, 256], [264, 275]]
    assert report['valid'] == [1478, 1488] and report['eligible_in_invalid'] == [10, 20]
    assert report['test_valid'] == [1180, 1190] and report['test_common'] == [1085, 1111]
    assert report['friday'] == dict(added_high=6, occupied=2, zero_rows=[2, 5], rows_min=10128,
                                    attempted_max=3757, nonzero_benign_min=6366, strict_majority_minutes_min=2)


@pytest.mark.parametrize('values', [(1, 1, 2, 3, 4), (1, 2, 2, 3, 5), (2, 2, 2, 2, 2)])
def test_integer_bounds_match_explicit_permutations(values):
    times = [datetime(2026, 1, 1, 1, 58) + timedelta(minutes=i) for i in range(5)]
    occupied = set(times)
    invalid = {times[1], times[4]}
    valid = occupied - invalid
    targets = [valid, {times[0], times[2]}, set()]
    for loss in (None, 1, 4):
        reduced = list(values)
        if loss is not None:
            reduced[loss] -= 1
        eligible = Counter(v for v in reduced if v)
        # Enumerate the full feasible set by assigning each minute directly.
        groups = {}
        for choice in set(permutations(values)):
            if loss is not None and values[loss] not in (choice[1], choice[4]):
                continue
            hours = (sum(choice[:2]), sum(choice[2:]))
            amounts = [sum(n for n, t in zip(choice, times) if t in target) for target in targets]
            groups.setdefault(hours, []).append(amounts)
        for (a, b), possibilities in groups.items():
            expected = [[min(col), max(col)] for col in zip(*possibilities)]
            assert bounds._bounds(Counter(values), eligible, occupied, invalid,
                                  {1: a, 2: b}, targets) == expected


def test_hour_balance_and_invalid_location_are_joint_requirements():
    times = [datetime(2026, 1, 1, h) for h in (1, 2)]
    # The only loss is a 2-row bucket becoming 1. Hour 1 has only one row.
    with pytest.raises(ValueError):
        bounds._bounds(Counter([1, 2]), Counter([1, 1]), set(times), {times[0]}, {1: 1, 2: 2}, [set()])
    # Each hourly total fits separately but the two-row size is unavailable.
    with pytest.raises(ValueError):
        bounds._bounds(Counter([1, 3]), Counter([1, 3]), set(times), set(), {1: 2, 2: 2}, [set()])


@pytest.mark.parametrize('n,floor,cap', [(3, 5, 5), (3, 6, 6), (4, 3, 9), (2, 1, 0)])
def test_ties_are_not_majorities(n, floor, cap):
    # Independent enumeration includes buckets larger than the minimum.
    # Other rows are the union of attempted and unresolved, counted once.
    smallest = n
    for totals in combinations_with_replacement(range(floor, floor+3), n):
        for others in combinations_with_replacement(range(cap+1), n):
            if sum(others) <= cap and all(b <= a for a, b in zip(totals, others)):
                smallest = min(smallest, sum(a-b > b for a, b in zip(totals, others)))
    assert bounds._majority(n, floor, cap) == smallest


def test_friday_shifted_hour_independently_changes_the_conservative_bound(inputs):
    # An internally balanced artificial perturbation of the hourly table.
    # It is not an accepted source. Check that the allocator uses hours.
    result, _ = deepcopy(inputs)
    diag = result['unresolved']['segments'][-1]
    hours = diag['original_source_clock_hour_counts']
    hours['16'] -= 1
    hours['17'] += 1
    policies = result['policies']
    u, b = (bounds._minutes(policies[p]['high_completion']['high_intervals']) for p in ('P_U', 'P_B'))
    row = policies['P_U']['segments'][-1]
    _, zero = bounds._segment(row, diag, result['record_channels']['segments'][-1], b-u)
    assert zero == [2, 4]


@pytest.mark.parametrize('case', ['profile', 'gate', 'fake_scope', 'high', 'forged', 'hour', 'hour_type',
                                  'loss', 'swapped', 'histogram', 'day', 'float', 'unsupported', 'unknown',
                                  'wrong_role', 'bucket_count', 'calendar', 'issued', 'unknown_reason',
                                  'group_shape', 'overall', 'counts_type'])
def test_unproven_or_invalid_margins_are_rejected(inputs, case):
    doc, cross = deepcopy(inputs)
    fri = doc['unresolved']['segments'][-1]
    if case == 'profile':
        cross['profile_sha256'] = '0' * 64
    elif case == 'gate':
        cross['gate'] = 'OPEN'
    elif case == 'fake_scope':
        cross['author_clock_assumed'] = True
    elif case == 'high':
        cross['high']['friday']['attempted_max'] += 1
    elif case == 'forged':
        cross['report_sha256'] = '1' * 64
    elif case == 'hour':
        fri['original_source_clock_hour_counts']['16'] += 1
    elif case == 'hour_type':
        fri['original_source_clock_hour_counts']['16'] = 34.0
    elif case == 'loss':
        fri['eligible_record_count'] -= 1
    elif case == 'swapped':
        doc['unresolved']['segments'].reverse()
    elif case == 'histogram':
        fri['count_histogram']['1'] += 1
    elif case == 'day':
        fri['original_source_clock_day_counts'] = {'private-example': 294}
    elif case == 'float':
        fri['calendar_minutes'] = 482.0
    elif case == 'unsupported':
        fri['count_histogram']['999'] = 0
    elif case == 'wrong_role':
        doc['policies']['P_U']['segments'][1]['role'] = 'train'
        doc['record_channels']['segments'][1]['role'] = 'train'
        doc['unresolved']['segments'][1]['role'] = 'train'
    elif case == 'bucket_count':
        doc['policies']['P_U']['segments'][1]['invalid_minutes'] = 0
    elif case == 'calendar':
        doc['unresolved']['segments'][1]['occupied_intervals'][0].update(
            start='2017-07-03 14:54:00.000000', end='2017-07-03 14:56:00.000000')
    elif case == 'issued':
        doc['real_training'] = 'COMPLETE'
    elif case == 'unknown_reason':
        doc['unresolved']['segments'][4]['excluded_reasons'] = {'other': 1}
    elif case == 'group_shape':
        doc['candidate']['history_minutes'] = [15, 31]
    elif case == 'overall':
        doc['unresolved']['all_source']['eligible_record_count'] -= 1
    elif case == 'counts_type':
        fri['original_source_clock_hour_counts']['16'] = True
    else:
        doc['unresolved_source_protocol'] = 1
    with pytest.raises(ValueError, match='^GATE_ZERO_BOUNDS_MISMATCH$'):
        bounds.summarize(doc, cross)
