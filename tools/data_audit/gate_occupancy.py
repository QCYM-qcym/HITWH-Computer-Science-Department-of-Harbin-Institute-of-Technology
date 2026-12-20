"""Describe source-code 0 occupancy on the public G13U minute axes.

Only valid completion buckets can turn a raw hit into an input hit. Every
localized exclusion taints its bucket in this audit. The raw hit intervals
do not identify eligible records within invalid buckets. The past counts
measure occupied minutes, not numbers of records or model contributions.
"""
from __future__ import annotations

from collections import Counter

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from .c17_g13u import POLICIES, rules


_ERROR = 'GATE_OCCUPANCY_MISMATCH'


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _past(runs, occupied, width):
    """Map ready endpoints to the count of occupied minutes in [t-H, t)."""
    from .gate_supply import _minutes

    result = {}
    for run in runs:
        points = sorted(_minutes([run]))
        if len(points) <= width:
            continue
        bits = np.fromiter((t in occupied for t in points), dtype=np.bool_, count=len(points))
        windows = sliding_window_view(bits, width + 1)
        result.update(zip(points[width:], windows[:, :-1].sum(axis=1).tolist(), strict=True))
    _require(result.keys() == _minutes(runs, width))
    return result


def _hits(diag, channels):
    from .gate_supply import _count, _minutes

    _require(diag['minute_domain'] == 'REGISTERED_MINUTES_UNION_OBSERVED_SOURCE_COMPLETION_MINUTES'
             and _count(diag['unplaced_records']) == 0)
    calendar = _count(diag['calendar_minutes'])
    for prefix, channel in (('', 'raw'), ('eligible_', 'eligible')):
        hist = diag[prefix + 'count_histogram']
        records = _count(diag[prefix + 'record_count'])
        _require(all(type(k) is str and str(_count(int(k))) == k for k in hist))
        _require(sum(_count(n) for n in hist.values()) == calendar
                 and sum(int(k) * n for k, n in hist.items()) == records
                 and records == _count(channels[channel + '_protocol_channels']['unresolved'])
                 and calendar - hist['0'] == _count(diag[prefix + 'occupied_minutes']))
    excluded = sum(_count(n) for n in diag['excluded_reasons'].values())
    _require(diag['record_count'] == diag['eligible_record_count'] + excluded)
    hits = _minutes(diag['occupied_intervals'])
    _require(len(hits) == diag['occupied_minutes'] and 0 <= len(hits) - diag['eligible_occupied_minutes'] <= excluded)
    return hits


def _coverage(axis, occupied, past):
    def describe(points, window):
        counts = [past[window][t] for t in points]
        return dict(total=len(points), occupied=len(occupied.intersection(points)),
                    past_min=min(counts), past_max=max(counts), past_any=sum(n > 0 for n in counts))

    return dict(current=dict(total=len(axis), occupied=len(axis & occupied)),
                h15=describe(past[15], 15), h15_common=describe(past[30], 15), h30=describe(past[30], 30))


def _outside(all_source, parts, total):
    """Outside the seven segments all eligible histogram mass must be at zero."""
    _require(all(set(d['excluded_reasons']) <= {'cross_partition'} for d in parts))
    reasons = all_source['excluded_reasons']
    _require(set(reasons) == {'cross_partition', 'outside_candidate_ranges'}
             and reasons['cross_partition'] == sum(d['excluded_reasons'].get('cross_partition', 0) for d in parts))
    extra = all_source['calendar_minutes'] - total['calendar']
    for key in ('count_histogram', 'eligible_count_histogram'):
        rest = Counter(all_source[key])
        for d in parts:
            rest.subtract(d[key])
        _require(rest.total() == extra and all(n >= 0 for n in rest.values()))
        if key == 'eligible_count_histogram':
            _require(rest['0'] == extra)
        else:
            _require(sum(int(k) * n for k, n in rest.items()) == reasons['outside_candidate_ranges'])
            outside = extra - rest['0']
    return outside


def _segments(source, supply, all_hits):
    from .gate_supply import _count, _minutes

    segments, seen, raw = [], set(), set()
    past = {15: {}, 30: {}}
    checks = source['policies']
    rows = checks['P_U']['segments']
    records = source['record_channels']['segments']
    diagnostics = source['unresolved']['segments']
    for i, (row, channel, diag) in enumerate(zip(rows, records, diagnostics, strict=True)):
        key, role = row['id'], row['role']
        _require(diag['id'] == channel['id'] == key and diag['role'] == channel['role'] == role)
        runs = row['valid_intervals']
        valid = _minutes(runs)
        occupied = _hits(diag, channel)
        axis = valid | occupied
        calendar = _count(diag['calendar_minutes'])
        day = min(valid).date().isoformat()
        _require(calendar == _count(row['calendar_minutes']) and len(valid) == _count(row['input_valid'])
                 and max(axis) - min(axis) < calendar * rules.MINUTE
                 and all(t.date().isoformat() == day for t in axis)
                 and not seen.intersection(axis) and occupied <= all_hits
                 and valid & all_hits == valid & occupied
                 and len(valid & occupied) <= diag['eligible_occupied_minutes']
                 and len(occupied - valid) <= _count(row['invalid_minutes']))
        seen.update(axis)
        raw.update(occupied)
        histories = {h: _past(runs, occupied, h) for h in past}
        for h, values in histories.items():
            past[h].update(values)
        for p in POLICIES:
            item = checks[p]['segments'][i]
            policy = supply['policies'][p]
            counts = policy['days'][i - 3] if role == 'test' else policy['stages'][role]
            _require(item['id'] == key and item['role'] == role and item['valid_intervals'] == runs
                     and (role != 'test' or counts['day'] == day)
                     and _count(counts['calendar']) == calendar and _count(counts['input_valid']) == len(valid)
                     and _count(counts['h15']) == len(histories[15]) and _count(counts['common']) == len(histories[30]))
        segments.append(dict(id=key, role=role, day=day, calendar=calendar, raw_occupied=len(occupied),
                             eligible_occupied=diag['eligible_occupied_minutes'],
                             **_coverage(valid, occupied, histories)))
    return segments, raw, past


def _combine(parts):
    result = {k: sum(row[k] for row in parts) for k in ('calendar', 'raw_occupied', 'eligible_occupied')}
    for name in ('current', 'h15', 'h15_common', 'h30'):
        result[name] = {}
        for key in parts[0][name]:
            combine = {'past_min': min, 'past_max': max}.get(key, sum)
            result[name][key] = combine(row[name][key] for row in parts)
    return result


def _policy(source, checked, test, segments, occupied, past):
    from .gate_supply import _count, _minutes

    info = source['high_completion']
    hits = _minutes(info['high_intervals'])
    days = []
    for segment, counts in zip(segments, checked['days'], strict=True):
        day = segment['day']
        high = {t for t in hits if t.date().isoformat() == day}
        clear = high - occupied
        _require(high <= past[30].keys() and len(high) == _count(counts['high_normal']))
        days.append(dict(day=day, high=len(high), high_occupied=len(high & occupied),
                         high_clear_with_past15=sum(past[15][t] > 0 for t in clear),
                         high_clear_with_past30=sum(past[30][t] > 0 for t in clear)))
    totals = {key: sum(row[key] for row in days) for key in days[0] if key != 'day'}
    overlap = info['unresolved_overlap']
    normal = _count(info['test_normal'])
    ordinary = _count(info['test_ordinary_normal'])
    normal_hits = _count(overlap['test_common_current_normal_with_unresolved'])
    ordinary_hits = _count(overlap['test_ordinary_normal_with_unresolved'])
    group = checked['high']
    _require(totals['high'] == len(hits) == _count(info['test_high_normal']) == _count(group['minutes'])
             and totals['high_occupied'] == _count(overlap['test_high_normal_with_unresolved'])
             == _count(group['unresolved_minutes'])
             and normal == ordinary + len(hits) == _count(checked['stages']['test']['normal'])
             and ordinary_hits <= ordinary == _count(group['ordinary_minutes'])
             and normal_hits == ordinary_hits + totals['high_occupied'] <= test['h30']['occupied']
             and normal - normal_hits <= test['h30']['total'] - test['h30']['occupied'])
    return dict(normal=normal, normal_occupied=normal_hits, ordinary=ordinary,
                ordinary_occupied=ordinary_hits, **totals, days=days)


def summarize(doc, supply):
    """Extend a pinned document and its gate_supply._summarize result, without I/O."""
    from .gate_supply import _DIGEST, _count

    try:
        source = doc['actual_result']
        _require(supply['schema'] == 'G13U_AGGREGATE_SUPPLY_V1' and supply['source_sha256'] == _DIGEST
                 and supply['gate'] == doc['decision']['Data_Gate'] == 'BLOCKED'
                 and supply['formal_experiments'] == 'NOT_RUN' and supply['model_common_valid_minutes'] is None
                 and source['candidate']['history_minutes'] == [15, 30]
                 and _count(source['unresolved_source_protocol']) == 0 and _count(source['unplaced_invalid_rows']) == 0
                 and 'EMPTY_OR_TAINTED_MINUTES_INVALID_EACH_SEGMENT_RESETS_HISTORY' in source['conditional_assumptions'])
        all_source = source['unresolved']['all_source']
        all_hits = _hits(all_source, source['all_source'])
        segments, raw, past = _segments(source, supply, all_hits)
        total, test = _combine(segments), _combine(segments[3:])
        outside = len(all_hits - raw)
        parts = source['unresolved']['segments']
        _require(len(segments) == 7 and len(raw) == total['raw_occupied']
                 and outside == _outside(all_source, parts, total)
                 and total['eligible_occupied'] == all_source['eligible_occupied_minutes'])
        overview = dict(calendar=all_source['calendar_minutes'], occupied=len(all_hits), registered=total['calendar'],
                        eligible_occupied=total['eligible_occupied'], outside_occupied=outside,
                        invalid_occupied=len(raw) - total['current']['occupied'])
        policies = {}
        for p in POLICIES:
            detail = source['policies'][p]
            _require(detail['high_completion'] == doc['policy_test_supply_summary'][p]['high_completion'])
            policies[p] = _policy(detail, supply['policies'][p], test, segments[3:], raw, past)
        return dict(all_source=overview, segments=segments, total=total, test=test, policies=policies)
    except (KeyError, TypeError, ValueError, IndexError, ArithmeticError, AttributeError):
        raise ValueError(_ERROR) from None
