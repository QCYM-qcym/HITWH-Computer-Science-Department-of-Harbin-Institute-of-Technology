"""Conditional Friday P_B history bounds from the reviewed clock projection.

The four explicit-attack windows share one shift. Counts constrain the last
occupied minute of a window, without recovering any individual attack label.
"""
from itertools import pairwise

from . import gate_alignment, gate_report, gate_shift

_ERROR = 'GATE_FRIDAY_MISMATCH'
_M = gate_shift._MINUTE


def _require(condition):
    if not condition:
        raise ValueError(_ERROR)


def _bounds(ranges, alignment):
    body = dict(alignment)
    expected = gate_alignment.REVIEWED_SHA256
    _require(body.pop('report_sha256') == expected)
    gate_report.checked(lambda: body, expected, _ERROR)
    h, shift = body['history'], body['shift_us']
    prefix, required = h['friday_first_non_normal'], h['friday_required_h30']
    _require(len(ranges) == shift['explicit_friday_calls'] == 4)
    check = gate_shift.scan(ranges, *shift['coarse'], prefix, h['friday_endpoints'], 30, required)
    _require(check['intervals'] == shift['intervals'] and check['cells'] == shift['cells'])
    lo, hi = check['intervals'][0][0], check['intervals'][-1][1]
    spans = sorted(ranges)
    _require(all(b < c for (_, b), (c, _) in pairwise(spans)))
    (_, first_end), (second_start, second_end), (third_start, _), (_, last_end) = spans

    # A closed span of L microseconds touches <= ceil(L/M)+1 minutes.
    # Each hit affects itself and at most 30 later endpoints. The earliest
    # explicit attack cannot precede the shared normal prefix.
    next_three = (last_end - second_start + _M - 1) // _M + 31
    last_two = (last_end - third_start + _M - 1) // _M + 31
    first_max = (first_end + hi) // _M
    _require(next_three < required and first_max - prefix + 31 + last_two < required)
    first = [prefix + required - next_three - 31, first_max]

    # With a common shift the second start is at least floor(gap/M) minutes
    # after the first end. If b is the second block's last attack, the first
    # two blocks can therefore hit <= b - prefix - gap + 2*31 endpoints.
    gap = (second_start - first_end) // _M
    second = [required - last_two + prefix + gap - 62, (second_end + hi) // _M]
    _require(prefix <= first[0] <= first[1] < (second_start + lo) // _M
             <= second[0] <= second[1] < (third_start + lo) // _M)

    # High endpoints are known to be normal under B. Only a last attack
    # strictly before the endpoint matters. Never use the next block early.
    groups = dict(clean=[], earlier=[], near=[], h15_uncertain=[])
    high = sorted(h['friday_high_full'] + h['friday_high_near'] + h['friday_high_added'])
    for point in high:
        if point < prefix:
            groups['clean'].append(point)
            continue
        if first[1] < point < (second_start + lo) // _M:
            earliest, latest = first
        else:
            _require(second[1] < point < (third_start + lo) // _M)
            earliest, latest = second
        if latest < point - 30:
            groups['clean'].append(point)
        else:
            _require(point - 30 <= earliest)
            if latest < point - 15:
                groups['earlier'].append(point)
            elif earliest >= point - 15:
                groups['near'].append(point)
            else:
                groups['h15_uncertain'].append(point)
    point, = groups['h15_uncertain']
    _require(first[1] < point < (second_start + lo) // _M)
    return dict(first_latest=first, second_latest=second, next_three_cap=next_three,
                last_two_cap=last_two, minimum_gap=gap,
                h15_possible_from_us=(point - 15) * _M - first_end, **groups)


def bounds(ranges, alignment):
    """Use only the supplied reviewed alignment and its four explicit ranges."""
    try:
        return _bounds(ranges, alignment)
    except (TypeError, ValueError, ArithmeticError, KeyError, AttributeError, IndexError):
        raise ValueError(_ERROR) from None
