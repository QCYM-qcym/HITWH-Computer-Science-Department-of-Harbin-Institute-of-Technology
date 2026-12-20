"""Conditional source-history bounds for the published G13U test runs.

The sets count normal *endpoints*. They never select observations for
preprocessing or remove attack/unknown minutes from a model's history.
This argument uses the registered run shape and nested label definitions.
It is not a reconstruction of event positions from marginal counts.
"""
from __future__ import annotations

from itertools import product

from . import gate_supply

_ERROR = 'GATE_HISTORY_BOUNDS_MISMATCH'
_H = 15


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _edges(u, b):
    """Possible paired normal suffixes (or prefixes) in one 15-point block.

    U is a subset of B. A block with k<15 normal positions can put its
    first break anywhere up to k. A shorter U prefix than B requires at
    least one B-only minute. The remaining U hits fit in the remaining B
    positions because u<b. Reversing the block gives the suffix case.
    """
    _require(0 <= u <= b <= _H)
    prefixes = (_H,) if b == _H else range(b + 1)
    for pb in prefixes:
        if u == b:
            yield pb, pb
        else:
            for pu in range(min(u, pb) + 1):
                yield pu, pb


def _prefix_pairs(first_u, first_b, second_u, second_b):
    """Count full 16-point windows crossing the join of the first two blocks."""
    first = _edges(first_u, first_b)
    second = _edges(second_u, second_b)
    for (su, sb), (pu, pb) in product(first, second):
        # If the B prefix consumes all B hits without filling block two,
        # minute 29 is non-normal under both policies. No full 16-point
        # window at a common endpoint can reach past that break.
        yield max(0, su + pu - _H), max(0, sb + pb - _H), pb == second_b < _H


def _run_floor(normal, short, full, isolated):
    """Lower bound on short-only full windows for an all-normal first block.

    Each normal run of length r costs min(r, 15) in N-B, and contributes
    min(max(r-15, 0), 15) to B-D. Remove the isolated minute(s) and the
    initial run of at least 15. Every remaining contributing run costs 15
    and adds at most 15. The initial contribution is exactly y.
    """
    budget = normal - short - isolated - _H
    _require(budget >= 0)
    return max(0, short - full - _H * (budget // _H))


def _counts(row, isolated):
    normal = row['normal']
    h15 = row['history']['15']
    short = h15['normal_eligible']
    current = row['common_label_counts']['normal']
    full = row['common_normal']
    a = h15['current_label_counts']['normal']
    first, second = normal - a - isolated, a - current
    # In the two split days the solitary initial valid minute and the
    # entire initial 15-point block of the long run are known normal.
    _require(not isolated or first == _H)
    low = max(0, short - current)
    if first == _H:
        low = max(low, _run_floor(normal, short, full, isolated))
    return dict(first=first, second=second, current=current, short=short, full=full,
                low=low, high=min(second, short - full))


def _nested(rows):
    # For every disjoint portion (warming up, H15-only, common), U/A
    # normal endpoints agree, and any supplemental B normals come from
    # U unknowns. The other U unknowns become B attacks.
    pieces = []
    for row in rows:
        axis = [row, row['history']['15']['current_label_counts'], row['common_label_counts']]
        labels = [[x[k] for k in ('normal', 'attack', 'unknown')] for x in axis]
        labels[0][2] -= row['invalid_minutes']
        labels.append([0, 0, 0])
        pieces.append([tuple(a - b for a, b in zip(left, right, strict=True))
                       for left, right in zip(labels[:-1], labels[1:], strict=True)])
    for u, b, a in zip(*pieces, strict=True):
        _require(min(*u, *b, *a) >= 0 and b[2] == a[2] == 0 and u[0] == a[0] <= b[0]
                 and u[1] <= b[1] <= a[1] == u[1] + u[2])
    # In this release all valid U unknowns are Attempted. A subset
    # contains definite attacks that B recovers as attack endpoints.
    u, b, _ = rows
    attempted = u['unknown'] - u['invalid_minutes']
    for row in rows:
        mixed = b['attack'] - u['attack'] if row is u else 0
        _require(gate_supply._count(row['attempted']) == attempted
                 and gate_supply._count(row['label_incomplete']) == (attempted if row is u else 0)
                 and gate_supply._count(row['attack_present_unknown']) == mixed
                 and gate_supply._count(row['attack_excluded_by_attempted']) == mixed
                 and gate_supply._count(row['attack_present']) == mixed + row['attack'])


def _pairs(rows, isolated):
    runs = rows[0]['valid_intervals']
    _require(all(row['valid_intervals'] == runs for row in rows)
             and [r['minutes'] for r in runs[:-1]] == [1] * isolated and runs[-1]['minutes'] > 2 * _H)
    _nested(rows)
    u, b, a = counts = [_counts(row, isolated) for row in rows]
    _require(u == a and u['short'] <= b['short'] and u['full'] <= b['full'])
    pairs = set()
    for yu, yb, break_at_end in _prefix_pairs(u['first'], b['first'], u['second'], b['second']):
        if not (u['low'] <= yu <= u['high'] and b['low'] <= yb <= b['high']):
            continue
        # Short clean windows among the common endpoints must be nested.
        # Equal current normal sets and a shared break at 29 force equal
        # clean-window sets as well. On Tuesday this rules out (7, 8).
        xu, xb = u['short'] - yu, b['short'] - yb
        if xu > xb or (break_at_end and u['current'] == b['current'] and xu != xb):
            continue
        pairs.add((yu, yb))
    _require(pairs)
    return counts, pairs


def _row(day, counts, possible):
    c, d, b = (counts[k] for k in ('current', 'full', 'short'))
    lo, hi = min(possible), max(possible)
    return dict(day=day, current=c, full=d, affected=c-d, near=[c-b+lo, c-b+hi],
                far_only=[b-d-hi, b-d-lo], short_only=[lo, hi])


def _with_pairs(audit):
    """Return the four daily projections and joint (U, B) short-only possibilities."""
    try:
        supply = gate_supply._summarize(audit)
        source = audit['actual_result']['policies']
        policies = ('P_U', 'P_B', 'P_A')
        summaries = {p: [] for p in policies}
        combinations = []
        for i, isolated in enumerate((1, 0, 0, 1)):
            rows = [source[p]['segments'][3 + i] for p in policies]
            for p, row in zip(policies, rows, strict=True):
                day = source[p]['days'][1 + i]
                _require(all(gate_supply._count(day[k]) == row[k] for k in
                             ('normal', 'attack', 'unknown', 'attack_present', 'attack_present_unknown',
                              'attack_excluded_by_attempted')))
            counts, pairs = _pairs(rows, isolated)
            combinations.append(pairs)
            for p, item in zip(policies, counts, strict=True):
                day = supply['policies'][p]['days'][i]['day']
                possible = {pair[int(p == 'P_B')] for pair in pairs}
                summaries[p].append(_row(day, item, possible))
        return summaries, combinations
    except (KeyError, TypeError, ValueError, IndexError, AttributeError, ArithmeticError):
        raise ValueError(_ERROR) from None


def summarize(audit):
    return _with_pairs(audit)[0]
