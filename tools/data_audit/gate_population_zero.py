"""Protocol-0 label compatibility on the two reviewed releases only.

The caller has bound both historical configurations and their execution
records. This additional projection does not establish source authenticity
or choose a per-minute assignment.
"""
from traffic_anomaly import release_minute_contract as codec
from traffic_anomaly._release_minutes import POLICIES

from . import gate_lineage, gate_profile
from .gate_supply import _count

_ERROR = 'GATE_POPULATION_ZERO_MISMATCH'


def _require(condition):
    if not condition:
        raise ValueError(_ERROR)


def _target(spec, clock, prior, diagnostic, channels, pairs):
    # Reuse the exact old/new interval difference, label-category and
    # eligible-count checks on these arguments, including the three Monday
    # segments. An already-computed report alone would not bind the inputs.
    gate_lineage._segment_delta(spec, clock, prior, diagnostic, channels, pairs)
    labels = diagnostic['original_labels']
    q, z = diagnostic['record_count'], diagnostic['eligible_record_count']
    k = labels.get('Portscan', 0)
    _require(type(q) is int and type(z) is int and 0 <= z <= q
             and set(labels) <= {'BENIGN', 'Portscan'}
             and k == (2 if spec['id'] == 'test_friday' else 0)
             and (not k or q == z))
    _require(all((item['id'], item['role']) == (spec['id'], spec['role'])
                 for item in (channels, diagnostic))
             and codec._same(q, channels['raw_protocol_channels']['unresolved'])
             and _count(diagnostic['unplaced_records']) == 0
             and codec._same(diagnostic['excluded_reasons'], {'cross_partition': q-z} if q > z else {}))
    fraction = diagnostic['eligible_unresolved_record_fraction']
    maximum = fraction['linear_quantiles']['max']
    kept = channels['eligible_completed_records']
    _require(fraction['definition'] == 'ELIGIBLE_UNRESOLVED_RECORD_COUNT_DIVIDED_BY_ELIGIBLE_COMPLETED_SOURCE_RECORD_COUNT'
             and _count(fraction['zero_denominator_minutes']) == 0
             and _count(fraction['buckets']) == spec['calendar_minutes'] <= kept - z
             and type(maximum) is float and 0 <= maximum < 1)

    # Mixed implies presence at the bucket level. Equality of sums forces
    # this implication in reverse. Retain the old policy even on buckets
    # which were tainted simply by the presence of a zero-coded row.
    attempted = _count(pairs[0][1]['attempted'])
    for policy, (old, new) in zip(POLICIES, pairs, strict=True):
        _require(codec._same(new['eligible_completed_records'], kept)
                 and _count(old['mixed']) == _count(new['mixed']))
        for row in (old, new):
            _require(_count(row['mixed']) == _count(row['attack_present'])
                     == _count(row['attack']) + _count(row['attack_present_unknown'])
                     and _count(row['attempted']) == attempted and _count(row['empty']) == 0
                     and _count(row['label_incomplete']) == (attempted if policy == 'P_U' else 0))
        if policy != 'P_U':
            _require(new['attack_present_unknown'] == 0)
    u, b, a = (current for _, current in pairs)
    _require(u['attack_present'] == b['attack_present']
             and _count(u['unknown']) - _count(u['invalid_minutes']) == attempted
             and _count(u['attack_present_unknown']) == _count(u['attack_excluded_by_attempted'])
             and a['attack_present'] == u['attack_present'] + attempted - u['attack_present_unknown'])
    return q, z, k


def targets(evidence):
    """Seven (raw zero rows, eligible zero rows, zero Portscan rows) triples."""
    try:
        old, cfg, audit, _ = evidence
        before, after = old['minute_audit'], audit['actual_result']
        _require(all(codec._same(stage['label_anomalies'], {}) and _count(stage['unplaced_invalid_rows']) == 0
                     for stage in (before, after)))
        specs = gate_profile._segments(cfg, after, cfg['expected_inputs'])
        times = old['time_only_label_blind_profile']['time_only_candidate_supply']
        zero = old['protocol0_investigation']['post_registration_protocol0_label_crosscheck']
        policy_pairs = [zip(before['conditional'][p]['segments'], after['policies'][p]['segments'], strict=True)
                        for p in POLICIES]
        groups = zip(specs, times, zero['registered_segments'], after['unresolved']['segments'],
                     after['record_channels']['segments'], *policy_pairs, strict=True)
        return tuple(_target(spec, time, prior, current, channels, pairs)
                     for spec, time, prior, current, channels, *pairs in groups)
    except (ValueError, LookupError, AttributeError, TypeError, ArithmeticError):
        raise ValueError(_ERROR) from None


def _interval(n, a, t, q, z, e):
    """Exact local bounds for zero-coded attack rows, or None if impossible.

    Raw classes are N/A/T. q and z count all and eligible zero rows. e is
    the eligible G13U total. Positive denominators and a maximum below one
    imply e > z, including in tainted buckets.
    """
    size = n + a + t
    if not (min(n, a, t) >= 0 and 0 <= z <= q <= size and z < e <= size and e - z <= size - q):
        return None
    if e < size:
        # P_A has no unknown with attack presence. Invalid buckets cannot
        # contain raw A or eligible T. All e-z eligible nonzeros need N.
        return (0, 0) if a == 0 and e - z <= n - q else None
    # G12 removes zero N/A and never T. Each bucket with attack or attempt
    # needs a retained N for mixed. The rest have N by e > z. Explicit A
    # requires a retained A as well, irrespective of the attempt count.
    low, high = max(0, q - n + 1), min(q, a - int(a > 0))
    return (low, high) if low <= high else None


def _verify(minutes, segments, goals):
    times, ids, _, owners = codec._axis(segments)
    _require(times == minutes.timestamps and ids == minutes.segment_ids
             and len(segments) == len(goals) == 7)
    totals = [[0, 0, 0, 0] for _ in segments]
    for owner, bucket in zip(owners, minutes.bucket_counts, strict=True):
        q = dict(bucket.raw_protocol_counts)['unresolved']
        z = dict(bucket.eligible_protocol_counts)['unresolved']
        bounds = _interval(*bucket.label_kind_counts[0], q, z, bucket.eligible_records)
        _require(bounds is not None)
        for i, value in enumerate((q, z, *bounds)):
            totals[owner][i] += value
    # Independent integer intervals sum without gaps. Compare segment totals
    # without retaining any witness positions or assigning protocol semantics.
    for (raw, kept, low, high), (q, z, k) in zip(totals, goals, strict=True):
        _require((raw, kept) == (q, z) and low <= k <= high)


def verify(minutes, segments, evidence):
    """After the caller's source, mixed and occupancy checks, require compatibility."""
    try:
        _verify(minutes, segments, targets(evidence))
    except (ValueError, LookupError, AttributeError, TypeError, ArithmeticError):
        raise ValueError(_ERROR) from None
