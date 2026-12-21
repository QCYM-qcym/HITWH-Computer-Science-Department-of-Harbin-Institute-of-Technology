"""Bound code-0 histories contributing to the no-backward-packet feature.

Only occupied ranks in a continuous valid interval enter a history. Giving
one whole lost minute to each exceptional row relaxes unknown multiplicity.
These are separate lower bounds, not reconstructed input values or scores.
"""
from bisect import bisect_left, bisect_right
from datetime import timedelta

from .gate_supply import _minutes

_ERROR = 'GATE_DIRECTION_HISTORY_MISMATCH'


def _covered(intervals, budget):
    """Maximum number of nonempty ordered rank intervals erased by budget."""
    if type(budget) is not int or not 0 <= budget <= 1510:
        raise ValueError(_ERROR)
    if not intervals:
        return 0
    left, right = zip(*intervals, strict=True)
    if (any(not 0 <= a < b <= 1510 for a, b in intervals)
            or sorted(left) != list(left) or sorted(right) != list(right)):
        raise ValueError(_ERROR)
    if budget >= right[-1] - left[0]:
        return len(intervals)
    if budget < min(b-a for a, b in intervals):
        return 0
    # State at r,k: best count using at most k of the ranks before r.
    # Either leave r-1 untouched, or erase a final run [r-x,r). For
    # any optimum its maximal final run is among these choices. Every
    # interval it covers is disjoint from the chosen prefix's intervals.
    table = [[0] * (budget + 1)]
    for r in range(left[0]+1, right[-1]+1):
        row = table[-1].copy()
        end = bisect_right(right, r)
        for x in range(1, min(budget, r-left[0])+1):
            count = end - bisect_left(left, r-x)
            if count > 0:
                prior = table[-x]
                for k in range(x, budget+1):
                    row[k] = max(row[k], prior[k-x] + count)
        table.append(row)
    return table[-1][-1]


def _remaining(hits, targets, width, budget):
    # Rank only hits strictly before the current minute, including t-H.
    window = timedelta(minutes=width)
    ranks = [(bisect_left(hits, t-window), bisect_left(hits, t)) for t in sorted(targets)]
    nonempty = [(a, b) for a, b in ranks if a < b]
    return len(nonempty) - _covered(nonempty, budget)


def bounds(data, excess, occupancy):
    """Separate extrema over the same source population for each question."""
    if len(excess) != 5:
        raise ValueError(_ERROR)
    all_hits = _minutes(data['unresolved']['all_source']['occupied_intervals'])
    policies = data['policies']
    high = {p: _minutes(policies[p]['high_completion']['high_intervals'])
            for p in ('P_U', 'P_B', 'P_A')}
    groups = {p: dict(current_min=0, h15_min=0, h30_min=0) for p in high}
    days = []
    for j, (row, budget) in enumerate(zip(occupancy['segments'][3:], excess[1:], strict=True), 3):
        runs = policies['P_U']['segments'][j]['valid_intervals']
        targets = _minutes(runs, 30)
        hits = sorted(all_hits & _minutes(runs))
        if (any(p['segments'][j]['valid_intervals'] != runs for p in policies.values())
                or len(targets) != row['h30']['total']
                or len(targets.intersection(hits)) != row['h30']['occupied']):
            raise ValueError(_ERROR)
        # A target belongs to a continuous run with at least 30 past
        # valid minutes. A gap or another segment cannot enter either view.
        day = dict(id=row['id'], h15_min=_remaining(hits, targets, 15, budget),
                   h30_min=_remaining(hits, targets, 30, budget))
        days.append(day)
        for policy, points in high.items():
            select = targets & points
            count = len(select.intersection(hits))
            check = occupancy['policies'][policy]['days'][j-3]
            if (len(select), count) != (check['high'], check['high_occupied']):
                raise ValueError(_ERROR)
            group = groups[policy]
            group['current_min'] += max(0, count-budget)
            for h in (15, 30):
                group[f'h{h}_min'] += _remaining(hits, select, h, budget)
    return dict(days=days, high_normal=groups,
                h15_min=sum(d['h15_min'] for d in days), h30_min=sum(d['h30_min'] for d in days))
