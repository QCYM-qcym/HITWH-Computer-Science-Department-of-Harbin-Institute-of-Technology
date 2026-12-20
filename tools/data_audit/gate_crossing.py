"""Conditional last-packet bucket bounds on the pinned G13U aggregates.

The caller binds the evidence. Assume an ordered generator per file, exact
microseconds, the same timeout, one persistent DEFAULT key, and at most one
output per generated flow. Records may have been dropped. Event time here
describes the packet that allows emission, never the CSV write or a score.
"""
from datetime import datetime, timedelta

from . import gate_occupancy, gate_unresolved
from .gate_days import _n
from .gate_supply import _count, _minutes, _segment, _TEST

_US = timedelta(microseconds=1)
_MINUTE = timedelta(minutes=1)
_ERROR = 'GATE_CROSSING_MISMATCH'


def _require(condition):
    if not condition:
        raise ValueError(_ERROR)


def _same_minute(points, earliest, spacing, shift):
    """Maximum trigger slots under relaxed constraints on sorted buckets."""
    count = 0
    for minute in points:
        # Earliest feasible choice leaves all later choices available.
        # Spacing exceeds a minute, so a bucket yields at most one slot.
        trigger = max(earliest, minute + shift)
        if trigger < minute + _MINUTE:
            count += 1
            earliest = trigger + spacing
    return count


def _bound(run, h, hits, first, gap, shift, same_key, suffix):
    targets = _minutes([run], h)
    points = sorted(targets & hits)
    # At most this many same-key starts can precede the left edge.
    # Subtract a tick because a last packet on the edge belongs inside.
    prefix = 1 + (min(targets) - _US - first) // gap
    _require(0 <= prefix <= 1440)
    # With p earlier last packets, first on-time trigger is no earlier
    # than the (p+1)th gap. Dropped rows and skipped late triggers only
    # loosen this upper bound. EOF is at or after the right edge.
    cap, best = max((p + _same_minute(points, first + (p+1)*gap, gap, shift), p)
                    for p in range(prefix+1))
    # Once late, the next same-key start cannot be in that last-packet
    # bucket. Each such row therefore witnesses a distinct endpoint.
    late = max(0, same_key - cap - suffix)
    _require(late <= len(points))
    return dict(targets=len(targets), occupied=len(points), prefix_cap=prefix,
                best_prefix=best, same_cap_at_best_prefix=cap-best, crossing_min=late)


def _day(i, key, clock, note, file, spec, g, gap):
    segment = g['policies']['P_U']['segments'][i]
    diag = g['unresolved']['segments'][i]
    channel = g['record_channels']['segments'][i]
    day, summary, _ = _segment(segment, key)
    _require(all(row['id'] == key and row['role'] == 'test' for row in (diag, channel, spec)))
    hits = gate_occupancy._hits(diag, channel)
    first, latest, eof_floor = (datetime.fromisoformat(clock[k]) for k in
                                ('min_start', 'max_start', 'max_end_under_us'))
    runs = segment['valid_intervals']
    run = runs[-1]
    end = datetime.fromisoformat(run['end'])
    duration = clock['duration_raw_max']*_US
    _require(first.date().isoformat() == day and first.date() == eof_floor.date()
             and first <= latest <= eof_floor <= latest + duration
             and end == datetime.fromisoformat(spec['end']) <= eof_floor
             and end - summary['calendar']*_MINUTE == datetime.fromisoformat(spec['start'])
             and _minutes(runs, 15) == _minutes([run], 15))
    # Earlier isolated valid minutes, if any, are conservatively omitted.
    counts = note['counts']
    n = _count(counts['reverse_public_reference_id'])
    zero = _count(file['protocol_counts']['0'])
    _require(note['file'] == clock['file'] and _n(clock['rows']) == _n(file['rows'])
             and 0 < n == _count(counts['reverse_public_reference_endpoint_direction'])
             == _count(counts['unordered_public_reference_endpoints']) <= zero
             and zero == _count(counts['protocol0_rows'])
             == _count(counts['flow_id_matches_record_endpoint_direction'])
             and (n-1)*gap <= latest-first)
    # All later ends are outside the registered day. Charge every outside
    # zero-coded row to the suffix, even if earlier or from a different key.
    suffix = _count(file['unresolved']['excluded_reasons'].get('outside_candidate_ranges', 0))
    _require(_count(diag['record_count']) + suffix == zero)
    shift = gap - duration
    _require(shift >= _US)
    row = dict(id=key, same_key=n, suffix_cap=suffix, min_shift_us=shift//_US)
    for name, h in (('current', 0), ('h15', 15), ('h30', 30)):
        row[name] = _bound(run, h, hits, first, gap, shift, n, suffix)
    return row


def bounds(i1, g):
    """Lower bounds by view. The three populations overlap, never add them."""
    try:
        clocks = i1['time_only_label_blind_profile']['files']
        refs = i1['protocol0_investigation']['reference_identity_orientation_crosscheck']['files']
        specs = i1['candidate_registration']['segments']
        _require(len(clocks) == len(refs) == len(g['files']) == 5 and len(specs) == 7)
        _require(_count(g['unresolved_source_protocol']) == 0
                 and [clock['file'] for clock in clocks] == i1['file_id_order']
                 and [f['file_id'] for f in g['files']] == [f['file_id'] for f in i1['minute_audit']['files']])
        gate_unresolved._check_boundaries(i1['candidate_registration'], g['unresolved'])
        # The historical check is strictly greater than T. T cannot be
        # smaller than any retained duration under these assumptions.
        gap = (1 + max(_n(day['duration_raw_max']) for day in clocks))*_US
        _require(gap > _MINUTE)
        days = [_day(i, key, clocks[i-2], refs[i-2], g['files'][i-2], specs[i], g, gap)
                for i, key in enumerate(_TEST, 3)]
        totals = {name+'_min': sum(d[name]['crossing_min'] for d in days)
                  for name in ('current', 'h15', 'h30')}
        return dict(totals, min_gap_us=gap//_US, days=days,
                    daily_h30_min=[d['h30']['crossing_min'] for d in days])
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError):
        raise ValueError(_ERROR) from None
