"""Necessary event-time bounds for the reviewed code-0 release aggregates.

Assume one ordered uninterrupted generator per file, the reviewed DEFAULT
key and timeout semantics, one output per retained flow, a shared integer
microsecond timeout and preserved timestamps and durations. The caller pins
the evidence. These bounds identify neither the generator nor live latency.
"""
from collections import Counter
from datetime import date, datetime, timedelta

from traffic_anomaly.release_minute_contract import _same

from . import gate_days, gate_lineage, gate_occupancy, gate_profile, gate_supply

_ERROR = 'GATE_TIMEOUT_MISMATCH'
_US = timedelta(microseconds=1)
_MINUTE = timedelta(minutes=1)


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _limits(span, n, timeout_min):
    """n observed starts share one key. Only interior unobserved starts count."""
    _require(gate_days._n(n) >= 2 and gate_days._n(timeout_min) <= gate_days._n(span))
    pairs = n - 1
    # The next opener must be strictly more than T microseconds later.
    upper = span // pairs - 1
    _require(timeout_min <= upper)
    # Even a dropped opening consumes one slot. Each such opening can
    # interrupt at most one adjacent pair of observed starts.
    hidden = span // (timeout_min + 1) - pairs
    return upper, hidden, max(0, pairs - hidden)


def _occupied(i1, g):
    source = g['unresolved']['all_source']
    runs = source['occupied_intervals']
    _require(type(runs) is list and 0 < len(runs) <= 1510
             and sum(gate_supply._count(r['minutes']) for r in runs) <= 1510)
    hits = gate_occupancy._hits(source, g['all_source'])
    by_hour = gate_days._counts(source['original_source_clock_hour_counts'], source['record_count'])
    _require(Counter(str(t.hour) for t in hits) <= by_hour)
    ordered = sorted(hits)
    gaps = Counter(str((b - a) // _MINUTE) for a, b in zip(ordered, ordered[1:]))
    _require(_same(source['occupied_bucket_gap_minutes'], dict(gaps)))
    # The last occupied minute drives the tighter cap. Check intersections
    # against the separately published segment runs, not only their totals.
    specs = i1['candidate_registration']['segments']
    _require(len(specs) == 7)
    for spec, diag, channel in zip(specs, g['unresolved']['segments'],
                                   g['record_channels']['segments'], strict=True):
        start, end = (datetime.fromisoformat(gate_profile.minute(spec[k])) for k in ('start', 'end'))
        _require(start < end and spec['id'] == diag['id'] == channel['id']
                 and gate_occupancy._hits(diag, channel) == {t for t in hits if start <= t < end})
    return hits


def _key_counts(note, total, global_keys):
    counts = note['counts']
    n = gate_supply._count(counts['reverse_public_reference_id'])
    k = gate_supply._count(note['distinct_protocol0_flow_id_hashes'])
    _require(2 <= n <= total and 1 + int(total > n) <= k <= min(total - n + 1, global_keys)
             and _same(note['distinct_protocol0_directional_endpoint_pair_hashes'], k))
    _require(_same(counts, dict(protocol0_rows=total, exact_public_reference_id=0,
        reverse_public_reference_id=n, unordered_public_reference_endpoints=n,
        reverse_public_reference_endpoint_direction=n, flow_id_matches_record_endpoint_direction=total,
        flow_id_matches_record_reverse_endpoint_direction=0)))
    return n, k


def _clock(day, clock, source, occupied):
    rows = source['rows']
    for key in ('start_dates', 'end_dates_under_us'):
        _require(_same(clock[key], {day: rows}))
    for key in ('invalid_timestamp', 'invalid_duration', 'negative_duration'):
        _require(_same(clock[key], 0))
    _require(_same(clock['fractional_digit_counts'], {'6': rows})
             and _same(clock['timestamp_formats'], {'ISO_NAIVE_24H': rows})
             and _same(clock['duration_formats'], {'integer_text': rows}))
    first, last, earliest, latest = (gate_lineage._source_clock(clock[key]) for key in
        ('min_start', 'max_start', 'min_end_under_us', 'max_end_under_us'))
    profile = source['time']
    _require(profile['min'] == first.isoformat() and profile['max'] == last.isoformat()
             and _same(profile['parsed'], rows) and _same(profile['invalid'], 0))
    duration = gate_days._n(clock['duration_raw_max'])
    # The historical audit counted long durations at fixed cutoffs.
    # Use their presence to check the maximum, never as a proposed timeout.
    previous = rows
    for key, cutoff in (('ge_120s', 120_000_000), ('gt_120s', 120_000_001),
                        ('gt_1h', 3_600_000_001), ('gt_1day', 86_400_000_001)):
        count = gate_days._n(clock['duration_long_counts'][key + '_under_us'])
        _require(count <= previous and bool(count) == (duration >= cutoff))
        previous = count
    _require(all(t.date().isoformat() == day for t in (first, last, earliest, latest))
             and first <= last and earliest <= latest
             and 0 <= (earliest - first) // _US <= duration
             and 0 <= (latest - last) // _US <= duration
             and gate_days._n(clock['duration_raw_min']) <= duration <= (latest - first) // _US)
    calendar = (latest.replace(second=0, microsecond=0) - earliest.replace(second=0, microsecond=0)) // _MINUTE + 1
    _require(_same(clock['occupied_completion_minutes_under_us'], calendar))
    _require(occupied and earliest < min(occupied) + _MINUTE and max(occupied) <= latest)
    span = (last - first) // _US
    # Every start precedes or equals the last packet. The last observed
    # occupied completion bucket is right-open. Multiplicity is unrestricted.
    cap = min(span, (max(occupied) + _MINUTE - first) // _US - 1)
    return duration, span, cap


def _bounds(i1, g):
    clocks = i1['time_only_label_blind_profile']
    study = i1['protocol0_investigation']
    orientation = study['reference_identity_orientation_crosscheck']
    keys = gate_supply._count(orientation['global_distinct_flow_id_hashes'])
    _require(orientation['source_identity_values_or_hashes_exported'] is False
             and _same(orientation['global_distinct_directional_endpoint_pair_hashes'], keys)
             and _same(g['unplaced_invalid_rows'], 0)
             and clocks['duration_status'] == 'RAW_NUMERIC_UNIT_NOT_SELF_DESCRIBING_ENDS_COMPUTED_UNDER_US_HYPOTHESIS')
    hits = _occupied(i1, g)
    days = []
    files = zip(i1['file_id_order'], clocks['files'], orientation['files'],
                study['post_registration_protocol0_label_crosscheck']['files'],
                i1['release_record_profile']['files'], i1['minute_audit']['files'], g['files'], strict=True)
    scanned = 0
    for i, (name, clock, note, check, source, old, current) in enumerate(files, 1):
        day = date(2017, 7, i + 2).isoformat()
        size = gate_days._n(source['rows'])
        scanned += size
        _require(name == clock['file'] == note['file'] == check['file'] and source['file_id'] == old['file_id']
                 == current['file_id'] == f'input_{i}' and _same([x['rows'] for x in (clock, old, current)], [size]*3))
        total = gate_supply._count(current['protocol_counts']['0'])
        _require(_same(old['protocol_counts']['0'], total) and _same(check['protocol0_rows'], total)
                 and _same(current['unresolved']['record_count'], total)
                 and _same(current['unresolved']['unplaced_records'], 0))
        n, k = _key_counts(note, total, keys)
        occupied = {t for t in hits if t.date().isoformat() == day}
        _require(len(occupied) <= total)
        duration, span, cap = _clock(day, clock, source, occupied)
        # At EOF each active bidirectional key accounts for at most one
        # retained flow. The number of directional IDs is an upper bound.
        days.append(dict(day=day, rows=total, reference_rows=n, reference_later_min=n-1,
                         tail_max=k, later_trigger_min=total-k, duration_max_us=duration,
                         span_us=span, capped_span_us=cap, start_only_max_us=span//(n-1)-1))

    _require(len(days) == 5 and _same(scanned, clocks['total_rows']) and _same(scanned, g['input_rows']))
    daily = {d['day']: d['rows'] for d in days}
    total = sum(daily.values())
    zero = g['unresolved']['all_source']
    _require(_same(zero['original_source_clock_day_counts'], daily)
             and all(t.date().isoformat() in daily for t in hits)
             and _same(zero['record_count'], total) and _same(g['protocol_counts']['0'], total)
             and _same(study['totals'], dict(matches_published_artifact_flow_id=0,
                 both_ports_zero=total, nonfinite_required_numeric=0, matches_published_artifact_endpoint_direction=0,
                 all_rows_scanned=scanned, protocol0_rows=total, both_direction_lengths_zero=total)))
    lower = max(d['duration_max_us'] for d in days)
    for d in days:
        high, hidden, direct = _limits(d['capped_span_us'], d['reference_rows'], lower)
        d.update(timeout_max_us=high, hidden_between_max=hidden, direct_pair_min=direct)
    totals = {k: sum(d[k] for d in days) for k in ('rows', 'reference_rows', 'reference_later_min',
              'tail_max', 'later_trigger_min', 'hidden_between_max', 'direct_pair_min')}
    # The same designated ID occurs in all five files.
    _require(keys <= totals['tail_max'] - 4)
    return dict(timeout_min_us=lower, timeout_max_us=min(d['timeout_max_us'] for d in days),
                days=days, **totals)


def bounds(i1, g) -> dict:
    """Compute necessary bounds from pinned I1 and G13U summaries only."""
    try:
        return _bounds(i1, g)
    except (ArithmeticError, ValueError, TypeError, AttributeError, LookupError, RuntimeError):
        raise ValueError(_ERROR) from None
