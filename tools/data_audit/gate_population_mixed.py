"""Joint compatibility of eligible-label summaries with a verified raw axis.

The minute package stores raw counts per class, not the labels of individually
excluded rows. Reconcile their possible joint effects without assigning rows.
This complements gate_population._compare on the reviewed, anomaly-free pair.
"""
from collections import Counter, defaultdict
from itertools import product

from traffic_anomaly import release_minute_contract as codec
from traffic_anomaly._release_minutes import POLICIES

_ERROR = 'GATE_POPULATION_MIXED_MISMATCH'
# The pinned report has at most two invalid minutes in any segment. Allow
# small artificial variants, but never an unbounded search on another release.
_MAX_AMBIGUOUS = 8
_MAX_STATES = 4096
_ZERO = (0,) * 5
_DAILY = ('attack_present', 'attack_present_unknown', 'attack_excluded_by_attempted')


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _options(raw, eligible):
    """Contributions to U/B/A mixed, Attempted, and additional A presence.

    A chosen subset of classes needs one row per class and sufficient total
    capacity. Every intermediate sum can be filled with unit rows. With no
    exclusions, the only possible subset is the full raw support.
    """
    choices = set()
    support = (tuple(bool(n) for n in raw),) if eligible == sum(raw) else product((False, True), repeat=3)
    for selected in support:
        if sum(selected) > eligible or any(use and not n for use, n in zip(selected, raw, strict=True)):
            continue
        if sum(n for use, n in zip(selected, raw, strict=True) if use) < eligible:
            continue
        n, a, t = selected
        # Historical definite_attack is set even on a rejected raw row.
        # P_A adds a minute only for an eligible attempt without raw attack.
        choices.add((int(n and a), int((n or t) and a), int(n and (a or t)),
                     int(t), int(t and not raw[1])))
    return choices


def _fits(groups, target):
    _require(len(groups) <= _MAX_AMBIGUOUS)
    states = {_ZERO}
    for choices in groups:
        next_states = set()
        for prior, choice in product(states, choices):
            value = tuple(x + y for x, y in zip(prior, choice, strict=True))
            if all(v <= limit for v, limit in zip(value, target, strict=True)):
                next_states.add(value)
                _require(len(next_states) <= _MAX_STATES)
        states = next_states
    return target in states


def _check(values, row):
    _require(codec._same(values, {key: row[key] for key in values}))


def _segment(minutes, indices, rows):
    ambiguous, fixed = [], list(_ZERO)
    empty = definite = excluded = eligible = 0
    attacks = [0] * 3
    for i in indices:
        bucket = minutes.bucket_counts[i]
        raw = bucket.label_kind_counts[0]
        _, a, t = raw
        _require(bucket.definite_attack_present is bool(a) and bucket.attempted_present is bool(t))
        empty += bucket.raw_records == 0
        eligible += bucket.eligible_records
        definite += bool(a)
        excluded += minutes.source_valid[i] and bool(a) and bool(t)
        for j, label in enumerate(minutes.label_kinds[i]):
            attacks[j] += label == 'attack'
        choices = _options(raw, bucket.eligible_records)
        _require(choices)
        if len(choices) == 1:
            for j, number in enumerate(choices.pop()):
                fixed[j] += number
        else:
            ambiguous.append(choices)
            _require(len(ambiguous) <= _MAX_AMBIGUOUS)

    target = tuple(row['mixed'] for row in rows) + (rows[0]['attempted'], rows[2]['attack_present'])
    _require(all(type(n) is int and 0 <= n <= len(indices) for n in target))
    fixed[4] += definite
    _require(_fits(ambiguous, tuple(x - y for x, y in zip(target, fixed, strict=True))))
    attempted = target[3]
    for j, row in enumerate(rows):
        present = definite if j != 2 else target[4]
        # With anomaly-free labels every present minute is either classified
        # attack or unknown. Empty buckets have no eligible Attempted record.
        _check(dict(empty=empty, attempted=attempted, eligible_completed_records=eligible,
                    label_incomplete=empty + (attempted if j == 0 else 0),
                    attack_present=present, attack_present_unknown=present - attacks[j],
                    attack_excluded_by_attempted=excluded if j == 0 else 0), row)


def verify(minutes, segments, source):
    """Require a compatible assignment, after original package and source checks."""
    try:
        _require(not any(n for _, n in minutes.label_anomaly_counts)
                 and codec._same(source.get('label_anomalies', {}), {})
                 and not minutes.unplaced_invalid_rows)
        times, ids, _, ordinals = codec._axis(segments)
        _require(times == minutes.timestamps and ids == minutes.segment_ids)
        policies = [source['policies'][p] for p in POLICIES]
        groups = [[] for _ in segments]
        for i, owner in enumerate(ordinals):
            groups[owner].append(i)
        days = defaultdict(lambda: [Counter() for _ in POLICIES])
        for segment, indices, *rows in zip(segments, groups, *(p['segments'] for p in policies), strict=True):
            _require(all((r['id'], r['role']) == (segment.id, segment.role) for r in rows))
            _segment(minutes, indices, rows)
            # Each reviewed segment belongs to one source day. Monday combines
            # three segments. Do not apportion a crossing segment by assumption.
            day = times[indices[0]].date()
            _require(times[indices[-1]].date() == day)
            for total, row in zip(days[day.isoformat()], rows, strict=True):
                total.update({k: row[k] for k in _DAILY})
        for (day, totals), *rows in zip(days.items(), *(p['days'] for p in policies), strict=True):
            for total, row in zip(totals, rows, strict=True):
                _check(dict(day=day, **total), row)
    except (TypeError, AttributeError, LookupError, ValueError, ArithmeticError):
        raise ValueError(_ERROR) from None
