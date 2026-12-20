"""Warm-up counts from registered aggregate margins, without source records."""
from collections import Counter
from copy import deepcopy
from itertools import permutations
from math import comb

import pytest

from tools.data_audit import gate_cross_warm as warm, gate_history_bounds, gate_profile


def _row(day, all_counts, common, overlap, first, second, flags):
    def counts(values):
        return dict(zip('NATX', values, strict=True))
    return dict(day=f'2017-07-0{day}', all=counts(all_counts), common=counts(common),
                overlap=counts(overlap), first=counts(first), second=counts(second),
                isolated=counts((len(flags)-30, 0, 0, 0)), flags=tuple(x == '1' for x in flags))


@pytest.fixture
def thursday():
    row = _row(6, (353,54,13,62), (337,54,11,50), (188,23,5,35), (14,0,1,0), (2,0,1,12),
               '111101010101010101010101010101')
    return row, {(0,0), (0,1), (0,2), (0,3), (1,2), (1,3)}


def test_tuesday_counts_different_attack_assignments_not_just_normal_positions():
    row = _row(4, (358,118,1,8), (335,113,0,6), (198,65,1,4), (15,0,0,0), (7,5,1,2),
               '0111111101010110101010101010101')
    pairs = gate_history_bounds._with_pairs(gate_profile.read_evidence()[2])[1][0]
    result = warm.candidates(row, pairs)
    assert type(result) is Counter
    assert result == Counter({(14,4-x,1,x,6,8): comb(4,x)*comb(3,2-x) for x in range(3)})
    assert result.total() == 21


def test_thursday_all_local_assignments_before_any_between_day_restriction(thursday):
    row, pairs = thursday
    before = deepcopy(thursday)
    result = warm.candidates(row, pairs)
    assert before == thursday
    assert len(result) == 30 and result.total() == 15 * comb(15, 2) * 13
    assert {key[-2:]: n for key,n in result.items() if key[:4] == (10,0,0,7)} == {
        (0,0): 1764, (0,1): 180, (0,2): 72}


def test_common_capacity_removes_infeasible_assignments_without_counting_the_isolated_point_twice():
    row = _row(7, (31,1,0,0), (0,1,0,0), (13,1,0,0), (15,0,0,0), (15,0,0,0), '1'*13 + '0'*18)
    assert warm.candidates(row, {(15,15)}) == Counter({(13,0,0,0,15,15): 1})
    row['overlap']['N'] -= 1
    with pytest.raises(ValueError, match='^GATE_CROSS_WARM_MISMATCH$'):
        warm.candidates(row, {(15,15)})


def test_isolated_flag_cannot_feed_a_sixteenth_minute_into_first_block():
    row = _row(7, (30,0,1,0), (0,0,0,0), (0,0,1,0), (15,0,0,0), (15,0,0,0), '1' + '0'*30)
    row['isolated'].update(N=0, T=1)
    assert warm.candidates(row, {(15,15)}) == {(0,0,1,0,15,15): 1}
    with pytest.raises(ValueError, match='^GATE_CROSS_WARM_MISMATCH$'):
        warm.candidates(row, {(0,0)})


def test_excess_work_is_rejected_before_enumeration(thursday, monkeypatch):
    row, pairs = thursday
    row['first'].update(N=4,A=4,T=4,X=3)
    row['all'].update(N=343,A=58,T=16,X=65)
    monkeypatch.setattr(warm, '_pieces', lambda *a: pytest.fail('oversized enumeration'))
    with pytest.raises(ValueError, match='^GATE_CROSS_WARM_MISMATCH$'):
        warm.candidates(row, pairs)


def test_grouped_piece_multiplicities_match_direct_16_point_windows():
    row = _row(5, (29,3,2,3), (3,1,1,2), (14,2,1,1), (13,1,1,0), (13,1,0,1), '10'*15)
    expected = Counter()
    for a,t in permutations(range(15), 2):
        for b,x in permutations(range(15,30), 2):
            seq = ['N'] * 30
            seq[a], seq[t], seq[b], seq[x] = 'A','T','A','X'
            occupied = tuple(seq[::2].count(k) for k in 'NATX')
            if not all(0 <= row['overlap'][k] - v <= row['common'][k] for k,v in zip('NATX', occupied)):
                continue
            clean = tuple(sum(set(seq[j:j+16]) <= chars for j in range(15)) for chars in ({'N'}, {'N','T'}))
            expected[occupied + clean] += 1
    assert len(expected) > 1
    assert warm.candidates(row, {k[-2:] for k in expected}) == expected


@pytest.mark.parametrize('change', ['short','bool','float','missing','negative','swapped','non_bool',
                                    'excess','no_pairs','bad_pair','bad_day'])
def test_invalid_or_unbounded_inputs_are_rejected(thursday, change):
    row, pairs = thursday
    if change == 'short':
        row['flags'] = row['flags'][1:]
    elif change == 'bool':
        row['first']['T'] = True
    elif change == 'float':
        row['common']['N'] = 337.
    elif change == 'missing':
        del row['overlap']['A']
    elif change == 'negative':
        row['first'].update(N=15,T=1,A=-1)
    elif change == 'swapped':
        row['all'].update(N=354,X=61)
    elif change == 'non_bool':
        row['flags'] = tuple(map(int, row['flags']))
    elif change == 'excess':
        row['overlap']['X'] = 63
    elif change == 'no_pairs':
        pairs = set()
    elif change == 'bad_pair':
        pairs = {(False,1)}
    else:
        row['day'] = 'unexpected'
    with pytest.raises(ValueError, match='^GATE_CROSS_WARM_MISMATCH$'):
        warm.candidates(row, pairs)
