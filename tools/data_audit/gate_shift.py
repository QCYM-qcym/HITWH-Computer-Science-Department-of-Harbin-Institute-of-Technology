"""Necessary clock-shift conditions for the pinned rule and calendar projections.

Only the stated source clock and integer duration hypothesis is tested. Overlap
with a rule is necessary, never sufficient for a particular label or minute.
"""
from datetime import datetime, timedelta
from itertools import pairwise

from . import gate_profile, gate_rule_pairs, gate_supply

_ERROR = 'GATE_SHIFT_MISMATCH'
_MINUTE = 60_000_000


def _require(condition):
    if not condition:
        raise ValueError(_ERROR)


def completion_ranges(table, audit_result, file_info, day_index, origin, *, attacks_only=False):
    """Return closed microsecond spans relative to the first common minute.

    Inputs are already pinned. Preserve every matching call in notebook order
    because a single observed label/category can have disjoint time supports.
    """
    try:
        _require(type(day_index) is int and 1 <= day_index <= 4 and type(attacks_only) is bool)
        day = gate_rule_pairs._DAYS[day_index]
        source = audit_result['files'][day_index]
        _require(file_info['file'] == day + '.csv' and source['file_id'] == f'input_{day_index + 1}')
        segment = audit_result['policies']['P_U']['segments'][day_index + 2]
        _require(type(origin) is datetime and origin.tzinfo is None and
                 origin == min(gate_supply._minutes(segment['valid_intervals'], 30)))
        base = (origin - datetime(1970, 1, 1)) // timedelta(microseconds=1)
        shortest, longest = file_info['duration_raw_min'], file_info['duration_raw_max']
        _require(type(shortest) is type(longest) is int and 0 <= shortest <= longest)

        calls = table['calls']
        available = gate_rule_pairs._rules(calls)[day]
        observed = set(gate_profile._pairs(source['label_category_counts'])) - {('BENIGN', '-1')}
        _require(observed and observed <= available.keys())
        spans = []
        for weekday, label, category, start, end, *_ in calls:
            if weekday != day or (label, category) not in observed or (attacks_only and category != '-1'):
                continue
            # Closed bounds on the start timestamp. Intersect with the integer
            # microsecond grid first, before adding the per-file duration envelope.
            left, right = -(-int(start) // 1000), int(end) // 1000
            _require(left <= right)
            spans.append((left + shortest - base, right + longest - base))
        _require(spans)
        return spans
    except (ValueError, TypeError, AttributeError, IndexError, KeyError, ArithmeticError):
        raise ValueError(_ERROR) from None


def _capacity(ordered, shift, start, size, history):
    """Count the union of endpoint spans after clipping possible completions."""
    covered = 0
    cursor = start
    for lo, hi in ordered:
        first = max(start, (lo + shift) // _MINUTE)
        last = (hi + shift) // _MINUTE
        if last < first or first >= size:
            continue
        # A completion can contaminate its own endpoint and the next H.
        stop = min(size, last + 1 + history)
        covered += max(0, stop - max(first, cursor))
        cursor = max(cursor, stop)
    return covered


def scan(ranges, lower, upper, start, size, history, required):
    """Partition an integer shift domain and merge adjacent surviving cells.

    The domain and returned intervals are closed. Work per rule is proportional
    to minute crossings, independent of the number of microseconds searched.
    """
    _require(all(type(x) is int for x in (lower, upper, start, size, history, required)))
    _require(lower <= upper and 0 <= start < size and history >= 0 and 0 <= required <= size)
    _require(type(ranges) is list and 0 < len(ranges) <= 51)
    _require(all(type(r) is tuple and len(r) == 2 and type(r[0]) is type(r[1]) is int
                 and r[0] <= r[1] for r in ranges))
    # The reviewed projection compares clocks on one source date.
    _require(upper - lower <= 24 * 60 * _MINUTE)
    ordered = sorted(ranges)
    cuts = {lower, upper + 1}
    for span in ordered:
        for value in span:
            before, after = (value + lower) // _MINUTE, (value + upper) // _MINUTE
            cuts.update(k * _MINUTE - value for k in range(before + 1, after + 1))
    intervals = []
    for first, stop in pairwise(sorted(cuts)):
        if _capacity(ordered, first, start, size, history) < required:
            continue
        if intervals and intervals[-1][1] + 1 == first:
            intervals[-1][1] = stop - 1
        else:
            intervals.append([first, stop - 1])
    return dict(cells=len(cuts) - 1, intervals=intervals)
