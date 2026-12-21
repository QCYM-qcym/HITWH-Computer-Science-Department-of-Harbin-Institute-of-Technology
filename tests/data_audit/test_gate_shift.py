"""Clock constraints from pinned projections and an independent tiny exhaustive oracle."""
from datetime import datetime, timedelta, timezone

import pytest

from tools.data_audit import gate_profile, gate_rules, gate_shift


MINUTE = 60_000_000
INTERVALS = [[-542_903_729, -512_117_092], [-492_216_553, 7_161_726]]


@pytest.fixture
def friday():
    i1, _, audit, _ = gate_profile.read_evidence()
    return (gate_rules.read_fields(), audit['actual_result'],
            i1['time_only_label_blind_profile']['files'][4], 4, datetime(2017, 7, 7, 12, 32))


def test_keep_multiple_calls_per_pair_and_filter_unobserved_categories(friday):
    spans = gate_shift.completion_ranges(*friday)
    assert spans == [(15_812_117_091, 17_348_582_076), (19_185_450_533, 21_241_699_231),
                     (1_933_990_572, 5_522_903_729), (5_460_000_001, 27_084_606_656),
                     (23_071_796_938, 24_372_216_553)]
    assert gate_shift.completion_ranges(*friday, attacks_only=True) == spans[:3] + spans[4:]


@pytest.mark.parametrize('index,origin,count,first', [
    (1, datetime(2017, 7, 4, 12, 26), 5, -487_161_727),
    (2, datetime(2017, 7, 5, 12, 15), 16, 2_026_211_817),
    (3, datetime(2017, 7, 6, 12, 32), 18, -965_119_951),
])
def test_durations_on_other_dates(index, origin, count, first):
    old, _, audit, _ = gate_profile.read_evidence()
    spans = gate_shift.completion_ranges(gate_rules.read_fields(), audit['actual_result'],
                                        old['time_only_label_blind_profile']['files'][index], index, origin)
    assert len(spans) == count and min(lo for lo, _ in spans) == first


def test_round_start_up_end_down_before_adding_duration(friday):
    table = friday[0]
    row = next(x for x in table['calls'] if x[:3] == ['friday', 'Portscan', '-1'])
    row[3], row[4] = str(int(row[3]) + 1), str(int(row[4]) - 1)
    assert gate_shift.completion_ranges(*friday)[0] == (15_812_117_092, 17_348_582_075)
    row[4] = str(int(row[3]) + 1)  # no microsecond grid point in this call
    with pytest.raises(ValueError, match='^GATE_SHIFT_MISMATCH$'):
        gate_shift.completion_ranges(*friday)


@pytest.mark.parametrize('bad', ['wrong_day', 'shift', 'tz', 'boolean', 'negative', 'missing_pair', 'index'])
def test_reject_incompatible_clock_evidence(friday, bad):
    table, audit, file, index, origin = friday
    if bad == 'wrong_day':
        file['file'] = 'thursday.csv'
    elif bad == 'shift':
        origin += timedelta(minutes=1)
    elif bad == 'tz':
        origin = origin.replace(tzinfo=timezone.utc)
    elif bad == 'boolean':
        file['duration_raw_min'] = True
    elif bad == 'negative':
        file['duration_raw_min'] = -1
    elif bad == 'missing_pair':
        audit['files'][index]['label_category_counts'][1]['attempted_category'] = '99'
    else:
        index = -1
    with pytest.raises(ValueError, match='^GATE_SHIFT_MISMATCH$'):
        gate_shift.completion_ranges(table, audit, file, index, origin)


def test_friday_cells_and_one_microsecond_neighbors(friday):
    spans = gate_shift.completion_ranges(*friday, attacks_only=True)
    args = (32, 450, 30, 256)
    assert gate_shift.scan(spans, -1_044_606_656, 7_161_726, *args) == dict(cells=142, intervals=INTERVALS)
    for edge in (-542_903_729, -512_117_092, -492_216_553):
        for delta in range(edge - 1, edge + 2):
            expected = [[delta, delta]] if any(x <= delta <= y for x, y in INTERVALS) else []
            assert gate_shift.scan(spans, delta, delta, *args) == dict(cells=1, intervals=expected)


def test_relaxing_minimum_duration_would_accept_one_extra_microsecond(friday):
    table, audit, file, index, origin = friday
    relaxed = gate_shift.completion_ranges(table, audit, dict(file, duration_raw_min=0),
                                           index, origin, attacks_only=True)
    result = gate_shift.scan(relaxed, -1_044_606_656, 7_161_726, 32, 450, 30, 256)
    assert result['intervals'] == [[-542_903_729, -512_117_091], INTERVALS[1]]


def test_tiny_exhaustive_scan_clips_before_history_and_handles_overlap():
    # A point ending before the prefix cannot affect any later endpoint.
    spans = [(-MINUTE, MINUTE - 1), (2 * MINUTE, 3 * MINUTE), (2 * MINUTE, 3 * MINUTE)]
    for start in (0, 1, 2):
        for history in (0, 1, 3):
            for required in range(6):
                expected = set()
                for d in range(-4, 5):
                    reachable = {i for i in range(start, 5) if any(
                        a + d < (i + 1) * MINUTE and b + d >= i * MINUTE for a, b in spans)}
                    if sum(any(i - history <= t <= i for t in reachable) for i in range(5)) >= required:
                        expected.add(d)
                result = gate_shift.scan(spans, -4, 4, start, 5, history, required)
                assert result['cells'] == 3
                assert {d for l, h in result['intervals'] for d in range(l, h + 1)} == expected


@pytest.mark.parametrize('ranges,params', [
    ([(1, 0)], (0, 0, 0, 2, 1, 1)),
    ([(0, True)], (0, 0, 0, 2, 1, 1)),
    ([(0, 0)], (1, 0, 0, 2, 1, 1)),
    ([(0, 0)], (0, 0, 0, 2, -1, 1)),
    ([(0, 0)], (0, 0, 0, 2, 1, True)),
])
def test_invalid_scan(ranges, params):
    with pytest.raises(ValueError, match='^GATE_SHIFT_MISMATCH$'):
        gate_shift.scan(ranges, *params)
