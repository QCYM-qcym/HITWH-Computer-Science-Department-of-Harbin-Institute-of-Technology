"""Artificial clocks and public marginals only, no replay of real records."""
from datetime import datetime, timedelta
from itertools import product

import pytest

from tools.data_audit import gate_crossing as crossing, gate_profile

_START = datetime(2000, 1, 1)
_M = timedelta(minutes=1)
_US = timedelta(microseconds=1)


def _inputs():
    i1, _, newer, _ = gate_profile.read_evidence()
    return i1, newer['actual_result']


def test_four_test_days_and_shared_clock():
    result = crossing.bounds(*_inputs())
    assert result['min_gap_us'] == 119_999_999
    assert result['daily_h30_min'] == [2, 4, 3, 5]
    days = result['days']
    assert [x['same_key'] for x in days] == [235, 246, 235, 233]
    assert [x['suffix_cap'] for x in days] == [1, 0, 2, 1]
    assert [x['min_shift_us'] for x in days] == [22, 1, 6, 6]
    assert [x['h30']['targets'] for x in days] == [454, 475, 452, 450]
    assert [x['h30']['occupied'] for x in days] == [249, 264, 234, 240]
    assert [x['h30']['same_cap_at_best_prefix'] for x in days] == [215, 225, 213, 210]
    for key, expected in [('current', [3, 4, 3, 6]), ('h15', [2, 4, 3, 6]), ('h30', [2, 4, 3, 5])]:
        assert [day[key]['crossing_min'] for day in days] == expected
        assert result[key + '_min'] == sum(expected)
        for day in days:
            row = day[key]
            assert row['best_prefix'] <= row['prefix_cap']
            assert row['best_prefix'] + row['same_cap_at_best_prefix'] + day['suffix_cap'] + row['crossing_min'] == day['same_key']


@pytest.mark.parametrize('offset', [-1, 0, 1])
def test_right_boundary_is_not_available_in_previous_bucket(offset):
    first = _START + _M + offset * _US
    assert crossing._same_minute([_START], first, 2*_M+_US, _US) == int(offset < 0)


@pytest.mark.parametrize('offset,expected', [(-1, 2), (0, 1), (1, 1)])
def test_prefix_excludes_the_left_edge(offset, expected):
    run = dict(start='2000-01-01 00:02:00.000000', end='2000-01-01 00:05:00.000000', minutes=3)
    values = crossing._bound(run, 0, set(), _START+offset*_US, 2*_M, _US, 1, 0)
    assert values['prefix_cap'] == expected


def test_suffix_allowance_and_early_isolated_endpoint():
    # A late tail record outside the target interval need not cross inside.
    run = dict(start='2000-01-01 00:00:00.000000', end='2000-01-01 00:02:00.000000', minutes=2)
    args = (run, 0, {_START}, _START, 2*_M, _US, 1)
    assert crossing._bound(*args, 0)['crossing_min'] == 1
    assert crossing._bound(*args, 1)['crossing_min'] == 0
    actual = crossing.bounds(*_inputs())
    assert [d['current']['targets'] for d in actual['days']] == [484, 505, 482, 480]


def test_strict_timeout_can_leave_a_record_in_same_or_next_bucket():
    # Identical duration 119 s, same-key packet at +120 s + 1 us.
    # Starting two seconds later changes the last-packet minute only.
    spacing = 2*_M + _US
    gap = spacing - timedelta(seconds=119)
    for s in (0, 2):
        first = _START + timedelta(seconds=s)
        last_bucket = _START + ((first - _START + timedelta(seconds=119)) // _M) * _M
        assert crossing._same_minute([last_bucket], first+spacing, spacing, gap) == int(s == 2)


@pytest.mark.parametrize('delta', [-1, 0, 1])
def test_tiny_clock_exhausts_every_occupied_subset_and_trigger(delta):
    # Exactly two legal ticks per occupied bucket. Enumerate all trigger
    # sequences including voluntary skips, independently of earliest fit.
    spacing, shift = 2*_M + delta*_US, _M - 2*_US
    for mask in product((False, True), repeat=5):
        starts = [_START + j*_M for j, flag in enumerate(mask) if flag]
        ticks = [(None, t + _M - 2*_US, t + _M - _US) for t in starts]
        for first in (_START, _START+_M-_US, _START+2*_M):
            best = 0
            for selected in product(*ticks):
                kept = [t for t in selected if t]
                if kept and kept[0] >= first and all(b-a >= spacing for a, b in zip(kept, kept[1:])):
                    best = max(best, len(kept))
            assert crossing._same_minute(starts, first, spacing, shift) == best


@pytest.mark.parametrize('fault', [
    'key', 'identity', 'day', 'eof', 'duration', 'outside', 'interval', 'occupied', 'role', 'common',
    'code', 'name', 'file_id', 'start', 'range',
])
def test_unsupported_or_inconsistent_inputs_fail_closed(fault):
    old, g = _inputs()
    clock = old['time_only_label_blind_profile']['files'][1]
    key = old['protocol0_investigation']['reference_identity_orientation_crosscheck']['files'][1]
    segment = g['policies']['P_U']['segments'][3]
    if fault == 'key':
        key['counts']['reverse_public_reference_id'] = True
    elif fault == 'identity':
        key['counts']['reverse_public_reference_endpoint_direction'] -= 1
    elif fault == 'day':
        key['file'] = 'wrong'
    elif fault == 'eof':
        clock['max_end_under_us'] = segment['valid_intervals'][-1]['start']
    elif fault == 'duration':
        clock['duration_raw_max'] = 119999977.0
    elif fault == 'outside':
        g['files'][1]['unresolved']['excluded_reasons']['outside_candidate_ranges'] = True
    elif fault == 'interval':
        segment['valid_intervals'][-1]['end'] = '2017-07-04 19:59:00.000000'
    elif fault == 'occupied':
        g['unresolved']['segments'][3]['occupied_intervals'].pop()
    elif fault == 'role':
        segment['role'] = 'train'
    elif fault == 'code':
        g['unresolved_source_protocol'] = False
    elif fault == 'name':
        old['file_id_order'][1] = 'friday.csv'
    elif fault == 'file_id':
        g['files'][1]['file_id'] = 'input_3'
    elif fault == 'start':
        old['candidate_registration']['segments'][3]['start'] = '2017-07-04 11:55:00.000000'
    elif fault == 'range':
        clock['max_end_under_us'] = '2017-07-04 20:10:00.000000'
    else:
        segment['common_input_valid'] -= 1
    with pytest.raises(ValueError, match='^GATE_CROSSING_MISMATCH$'):
        crossing.bounds(old, g)
