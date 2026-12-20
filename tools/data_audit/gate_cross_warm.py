"""Count local warm-up arrangements consistent with published day margins.

The optional isolated minute contributes to occupancy only. Multiplicities
count assignments to these 30 or 31 positions, never entire data histories.
"""
from __future__ import annotations

from collections import Counter
from datetime import date
from itertools import combinations, product
from math import comb

_ERROR = 'GATE_CROSS_WARM_MISMATCH'
_KINDS = 'NATX'
_WIDTH = 15
_LIMIT = 1_100_000  # Largest registered space: 1,081,080 four-class assignments.


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _ways(counts):
    n, a, t = (counts[k] for k in 'NAT')
    return comb(_WIDTH, n) * comb(_WIDTH - n, t) * comb(_WIDTH - n - t, a)


def _pieces(counts, flags):
    """Group a block by occupancy and by clean length at its inner edge."""
    positions = range(_WIDTH)
    hits = {i for i in positions if flags[i]}
    pieces = Counter()
    for chosen in combinations(positions, counts['N']):
        rest = set(positions).difference(chosen)
        u = min(rest, default=_WIDTH)
        on = len(hits.intersection(chosen))
        for attempted in combinations(sorted(rest), counts['T']):
            other = rest.difference(attempted)
            b = min(other, default=_WIDTH)
            ot = len(hits.intersection(attempted))
            marked = len(hits) - on - ot
            # A and X break both normal histories. Sum their placements
            # exactly, separating marked and unmarked positions.
            for oa in range(max(0, marked - counts['X']), min(marked, counts['A']) + 1):
                choices = comb(marked, oa) * comb(len(other) - marked, counts['A'] - oa)
                pieces[(on, oa, ot, marked - oa, u, b)] += choices
    _require(pieces.total() == _ways(counts))
    return pieces


def _count(row, pairs):
    _require(type(row) is dict and date.fromisoformat(row['day']).isoformat() == row['day'])
    _require(type(pairs) in (set, frozenset) and 0 < len(pairs) <= comb(_WIDTH + 2, 2))
    for pair in pairs:
        _require(type(pair) is tuple and len(pair) == 2 and all(type(n) is int for n in pair)
                 and 0 <= pair[0] <= pair[1] <= _WIDTH)
    first, second, isolated = row['first'], row['second'], row['isolated']
    for counts in (first, second, isolated, row['all'], row['common'], row['overlap']):
        _require(type(counts) in (dict, Counter) and counts.keys() == set(_KINDS)
                 and all(type(n) is int and 0 <= n <= 1440 for n in counts.values()))
    extra = sum(isolated.values())
    flags = row['flags']
    _require(sum(first.values()) == sum(second.values()) == _WIDTH and extra <= 1
             and type(flags) is tuple and len(flags) == 2 * _WIDTH + extra and all(type(b) is bool for b in flags))
    _require(sum(row['all'].values()) <= 1440 and all(
        row['overlap'][k] <= row['all'][k] == first[k] + second[k] + isolated[k] + row['common'][k]
        for k in _KINDS))
    _require(_ways(first) * _ways(second) <= _LIMIT)
    # Reverse the first block to measure its suffix with the same prefix
    # calculation. A run crossing the join contributes max(0, r-15) windows.
    left = _pieces(first, flags[extra:extra + _WIDTH][::-1])
    right = _pieces(second, flags[-_WIDTH:])
    out = Counter()
    for (a, n), (b, m) in product(left.items(), right.items()):
        y = tuple(max(0, a[i] + b[i] - _WIDTH) for i in (4, 5))
        if y in pairs:
            hits = tuple(a[i] + b[i] + isolated[k] * flags[0] for i, k in enumerate(_KINDS))
            if all(0 <= row['overlap'][k] - v <= row['common'][k] for k, v in zip(_KINDS, hits)):
                out[hits + y] += n * m
    _require(out)
    return out


def candidates(row, pairs):
    """Map (occupied N, A, T, X, short-only U, B) to local arrangement counts."""
    try:
        return _count(row, pairs)
    except (KeyError, TypeError, ValueError, AttributeError, ArithmeticError):
        raise ValueError(_ERROR) from None
