"""Thursday bounds on pinned aggregates. Rule clocks apply only to the gap."""
from datetime import timedelta

from . import gate_history_bounds, gate_occupancy, gate_supply

_ERROR = 'GATE_THURSDAY_MISMATCH'
_MINUTE = 60_000_000


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _observed(segments, joint, occupied):
    u, b, a = segments
    gate_history_bounds._nested(segments)
    # N is normal under both policies. T is normal only under B.
    # U-clean H30 windows are a subset of B-clean H30 windows. At most
    # the increase can end in T. The rest of T has an earlier B attack.
    added = b['common_label_counts']['normal'] - u['common_label_counts']['normal']
    extra = b['common_normal'] - u['common_normal']
    _require(added == u['common_label_counts']['unknown'] - u['common_attack_excluded_unknown']
             and 0 <= extra <= added and u['common_normal'] == a['common_normal'])
    day = joint['days'][2]
    _require(joint['author_clock_assumed'] is False and joint['class_order'] == list('NATX')
             and day['day'] == '2017-07-06')
    counts, = day['common_occupied']
    totals = (u['common_label_counts']['normal'], u['common_label_counts']['attack'],
              added, u['common_attack_excluded_unknown'])
    _require(all(gate_supply._count(x) <= n for x, n in zip(counts, totals, strict=True))
             and sum(counts) == occupied)
    with_zero = counts[2]
    without = added - with_zero
    # The two subgroup lower bounds need not be attained simultaneously.
    return dict(added=added, added_full=extra, prior_explicit_min=added-extra,
                code0=with_zero, without_code0=without,
                code0_prior_explicit_min=max(0, with_zero-extra),
                without_code0_prior_explicit_min=max(0, without-extra))


def _gap(ranges, intervals, high):
    _require(len(ranges) == 18 and len(intervals) == 2)
    for left, right in (*ranges, *intervals):
        _require(type(left) is type(right) is int and left <= right)
    _require(intervals[0][1] < intervals[1][0])
    # Floor the outermost closed completion clock bounds to minute indices.
    # Taking the hull across shifts is conservative even for disjoint cells.
    first, last = min(high)-30, max(high)
    before, after = [], []
    for left, right in ranges:
        lo = (left + intervals[0][0]) // _MINUTE
        hi = (right + intervals[-1][1]) // _MINUTE
        _require(hi < first or lo > last)
        if hi < first:
            before.append(hi)
        else:
            after.append(lo)
    return dict(clean=sorted(high), left_end=max(before), right_start=min(after))


def bounds(ranges, alignment, audit_result, joint):
    """Use caller-pinned G13U, cross and alignment inputs. No source reads."""
    try:
        policies = [audit_result['policies'][p] for p in ('P_U', 'P_B', 'P_A')]
        segments = [p['segments'][5] for p in policies]
        common = []
        for row in segments:
            day, _, points = gate_supply._segment(row, 'test_thursday')
            _require(day == '2017-07-06' and len(row['valid_intervals']) == 1)
            common.append(points)
        _require(common[0] == common[1] == common[2])
        axis = common[0]
        occupied = gate_supply._minutes(audit_result['unresolved']['all_source']['occupied_intervals'])
        diag = audit_result['unresolved']['segments'][5]
        channel = audit_result['record_channels']['segments'][5]
        _require(gate_supply._count(audit_result['unresolved_source_protocol']) == 0
                 and diag['id'] == channel['id'] == 'test_thursday'
                 and axis & occupied == axis & gate_occupancy._hits(diag, channel))
        observed = _observed(segments, joint, len(axis & occupied))
        origin = min(axis)
        high = [axis & gate_supply._minutes(p['high_completion']['high_intervals']) for p in policies]
        _require(len(high[0]) == 3 and high[0] == high[1] == high[2])
        indices = {(t-origin)//timedelta(minutes=1) for t in high[0]}
        conditional = _gap(ranges, alignment['shift_us']['intervals'], indices)
        return dict(observed=observed, conditional=conditional)
    except (KeyError, ValueError, IndexError, TypeError, ArithmeticError, AttributeError):
        raise ValueError(_ERROR) from None
