"""Necessary normal-run edges from published G13U margins only.

Offsets are zero-based at the first common endpoint of the given day.
Non-normal under P_U includes unknowns. No author rule clocks, source
rows, model predictions or modifications to history are involved.
"""
from datetime import timedelta

from . import gate_history_bounds, gate_occupancy, gate_profile, gate_supply

_ERROR = 'GATE_PREFIX_MISMATCH'
_MINUTE = timedelta(minutes=1)


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _edges(total, full, short, window):
    """Assume a clean 2W warm-up on one uninterrupted sequence."""
    _require(0 <= full == short < total and window > 0)
    # After a break, the (W+1)th consecutive normal would be clean over
    # W+1 cells but not 2W+1. Equality excludes that endpoint, hence all
    # full endpoints form a prefix and the final normal run has length <= W.
    return full, max(full, total-1-window)


def _axis(row):
    runs = row['valid_intervals']
    _require(len(runs) == 2 and runs[0]['minutes'] == 1)
    common = gate_supply._minutes(runs, 30)
    _require(len(common) == row['common_input_valid'] == runs[-1]['minutes']-30)
    return min(common), common


def _derive(audit):
    history, pairs = gate_history_bounds._with_pairs(audit)
    g = audit['actual_result']
    u, b = (g['policies'][k] for k in ('P_U', 'P_B'))
    tue, fri = (u['segments'][i] for i in (3, 6))
    t_origin, _ = _axis(tue)
    f_origin, common = _axis(fri)
    # The isolated valid minute and first 15 long-run minutes are all
    # normal. In the subsequent 15 minutes a break cannot age out, hence
    # the number of clean H15-only endpoints equals the normal prefix.
    t = gate_history_bounds._counts(tue, 1)
    _require(t['first'] == 15 and t['second'] < 15 and len(pairs[0]) == 1)
    (prefix, _), = pairs[0]
    _require(0 <= prefix <= t['second'])
    # Friday has no non-normal warm-up minutes under U (thus also B).
    f = gate_history_bounds._counts(fri, 1)
    _require(f['first'] == f['second'] == 15 and pairs[3] == {(15, 15)})
    n = len(common)
    first, last = _edges(n, f['full'], f['short']-15, 15)
    _require(history['P_U'][3]['far_only'] == [0, 0] and f['current'] < n)
    # Under B every *valid* non-normal is an explicit attack. A clean
    # 30-minute warm-up contributes precisely 15 H15-only clean endpoints.
    pb = gate_history_bounds._counts(b['segments'][6], 1)
    _require(pb['first'] == pb['second'] == 15 and first <= pb['full'] <= pb['short']-15 <= n)

    def offsets(points):
        return {(t-f_origin)//_MINUTE for t in common & points}

    diag, channel = g['unresolved']['segments'][6], g['record_channels']['segments'][6]
    _require(gate_supply._count(g['unresolved_source_protocol']) == 0
             and diag['id'] == channel['id'] == fri['id']
             and diag['role'] == channel['role'] == 'test'
             and diag['original_source_clock_day_counts'] == {f_origin.date().isoformat(): diag['record_count']})
    hits = gate_occupancy._hits(diag, channel)
    _require(common & hits == common & gate_supply._minutes(g['unresolved']['all_source']['occupied_intervals']))
    high_u, high_b = (offsets(gate_supply._minutes(p['high_completion']['high_intervals'])) for p in (u, b))
    clean = set(range(first))
    _require(high_u <= high_b and not (high_b-high_u) & clean and first not in high_u)
    return dict(author_clock_assumed=False, tuesday_origin=t_origin.isoformat(),
                tuesday_first_non_normal=prefix-15, friday_origin=f_origin.isoformat(),
                friday_first_non_normal=first, friday_last_non_normal_at_least=last,
                friday_endpoints=n, friday_p_b_full=pb['full'],
                friday_required_h30=n-pb['full'], friday_required_h15=n-(pb['short']-15),
                friday_prefix_code0=len(clean & offsets(hits)),
                friday_high_full=sorted(high_u & clean), friday_high_near=sorted(high_u-clean),
                friday_high_added=sorted(high_b-high_u))


def derive():
    """Read one pinned aggregate. Never accept caller paths or labels."""
    try:
        return _derive(gate_profile._read_pinned(gate_supply._SOURCE.name, gate_supply._DIGEST))
    except (OSError, ValueError, TypeError, AttributeError, KeyError, IndexError, ArithmeticError):
        raise ValueError(_ERROR) from None
