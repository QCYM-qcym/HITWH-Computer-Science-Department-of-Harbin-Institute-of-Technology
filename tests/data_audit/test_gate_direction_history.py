"""Independent exhaustive checks for overlapping histories of code-0 minutes."""
from datetime import datetime, timedelta
from itertools import combinations, product

import pytest

from tools.data_audit import gate_direction_history as history


def _brute(intervals, k):
    sets = [set(range(l, r)) for l, r in intervals]
    # Every subset with at most k erased ranks, not the DP recurrence.
    return max(sum(s <= set(lost) for s in sets)
               for lost in combinations(range(6), k))


def test_equal_edges_duplicate_windows_gaps_and_all_erasure_budgets():
    cases = 0
    for mask in product((0, 1), repeat=6):
        hits = [i for i, flag in enumerate(mask) if flag]
        for width in (1, 2, 3, 5, 6):
            intervals = [(sum(t < m-width for t in hits), sum(t < m for t in hits))
                         for m in range(width, 7)]
            nonempty = [(l, r) for l, r in intervals if r > l]
            for k in range(7):
                assert history._covered(nonempty, k) == _brute(nonempty, k)
                cases += 1
    assert cases == 2240


def test_half_open_past_ignores_current_and_may_share_one_loss():
    day = datetime(2000, 1, 1)
    m = timedelta(minutes=1)
    hits = [day, day+15*m, day+16*m]
    # At 15 the current hit is excluded. At 16 and 17 the same point
    # occurs twice, but 17 also needs the hit at 16.
    assert history._remaining(hits, {day+15*m, day+16*m, day+17*m}, 15, 1) == 2
    assert history._remaining(hits, {day+16*m, day+17*m}, 15, 2) == 0
    assert history._remaining(hits, {day+60*m}, 15, 0) == 0
    assert history._remaining(hits, set(), 30, 2) == 0
    assert history._covered([(0, 1), (0, 1), (1, 2)], 1) == 2
    assert history._covered([(0, 2), (1, 3), (2, 4)], 2) == 1


@pytest.mark.parametrize('k', [-1, True, 2.0, 1511])
def test_invalid_exception_counts(k):
    with pytest.raises(ValueError):
        history._covered([(0, 1)], k)


def test_non_monotone_endpoints_cannot_use_rank_recurrence():
    with pytest.raises(ValueError):
        history._covered([(0, 3), (1, 2)], 1)
