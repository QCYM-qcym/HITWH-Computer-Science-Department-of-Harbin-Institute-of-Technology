"""Necessary bounds on unresolved rows, conditional on the two reviewed audits.

The allocation uses hourly row totals, bucket-size histograms, occupancy and
validity. Separate extrema need not coexist. Fraction quantiles and the full
labelled row sequence may impose additional restrictions.
"""
from collections import Counter
from datetime import timedelta
from itertools import product

from traffic_anomaly.release_minute_contract import _same

from . import gate_cross, gate_cross_high, gate_occupancy, gate_profile
from .gate_supply import _DEVELOPMENT, _TEST, _count, _minutes

_ERROR = 'GATE_ZERO_BOUNDS_MISMATCH'


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _merge(left, right):
    if left is None:
        return right
    return [[min(a, c), max(b, d)] for (a, b), (c, d) in zip(left, right, strict=True)]


def _hourly(hist, slots, hours, targets):
    """Allocate 3/4/5-row buckets. The other multiplicities then follow.

    Each hour must match both its number of occupied positions and its row
    total. With those fixed, tracking the remaining large buckets suffices:
    the global totals also force the remaining counts of ones and twos.
    """
    sizes = (3, 4, 5)
    start = tuple(hist[k] for k in sizes)
    states = {start: [[0, 0] for _ in targets]}
    for h, n in slots.items():
        updated = {}
        for remaining, bounds in states.items():
            for used in product(*(range(k + 1) for k in remaining)):
                large = [size for size, count in zip(sizes, used) for _ in range(count)]
                twos = hours[h] - n - (sum(large) - len(large))
                ones = n - twos - len(large)
                if ones < 0 or twos < 0:
                    continue
                values = [1] * ones + [2] * twos + large
                # Positions within an hour are interchangeable for this
                # relaxation. Take smallest/largest sizes independently.
                candidate = [[lo + sum(values[:target[h]]), hi + sum(values[n-target[h]:])]
                             for target, (lo, hi) in zip(targets, bounds, strict=True)]
                key = tuple(a - b for a, b in zip(remaining, used))
                updated[key] = _merge(updated.get(key), candidate)
        states = updated
    return states.get((0, 0, 0))


def _bounds(raw, eligible, occupied, invalid, hours, targets):
    """Match the registered shape: at most two tainted hits and one lost row."""
    for hist in (raw, eligible):
        _require(set(hist) <= {1, 2, 3, 4, 5} and all(_count(n) > 0 for n in hist.values()))
    _require(raw.total() == len(occupied) and invalid <= occupied and len(invalid) <= 2
             and sum(raw[k] for k in (3, 4, 5)) <= 4
             and set(hours) == {t.hour for t in occupied}
             and sum(hours.values()) == sum(k*n for k, n in raw.items()))
    # A single excluded row changes exactly one raw bucket of size k to
    # k-1, disappearing from the positive histogram when k == 1.
    loss = raw - eligible
    if loss:
        k, = loss
        _require(loss.total() == 1 and eligible == raw - loss + Counter([k-1] if k > 1 else []))
    else:
        _require(eligible == raw)
    valid = occupied - invalid
    slots = Counter(t.hour for t in valid)
    weights = [Counter(t.hour for t in valid & target) for target in targets]
    result = None
    for choice in product(raw, repeat=len(invalid)):
        removed = Counter(choice)
        if not loss <= removed <= raw:
            continue
        residual = Counter(hours)
        for t, n in zip(sorted(invalid), choice, strict=True):
            residual[t.hour] -= n
        if any(rows < slots[h] or (not slots[h] and rows) for h, rows in residual.items()):
            continue
        candidate = _hourly(raw - removed, slots, residual, weights)
        if candidate is not None:
            result = _merge(result, candidate)
    _require(result is not None)
    return result


def _segment(row, diag, channel, added):
    occupied = gate_occupancy._hits(diag, channel)
    valid = _minutes(row['valid_intervals'])
    common = _minutes(row['valid_intervals'], 30)
    day = min(valid).date().isoformat()
    span = valid | occupied
    lost = diag['record_count'] - diag['eligible_record_count']
    _require(row['id'] == diag['id'] == channel['id'] and row['role'] == diag['role'] == channel['role']
             and _count(row['calendar_minutes']) == diag['calendar_minutes']
             and row['calendar_minutes'] == len(valid) + _count(row['invalid_minutes'])
             and max(span) - min(span) < timedelta(minutes=row['calendar_minutes'])
             and lost in (0, 1) and _same(diag['excluded_reasons'], {'cross_partition': 1} if lost else {})
             and len(valid) == _count(row['input_valid']) and len(common) == _count(row['common_input_valid'])
             and all(t.date().isoformat() == day for t in span)
             and _same(diag['original_source_clock_day_counts'], {day: diag['record_count']}))
    by_hour = diag['original_source_clock_hour_counts']
    hours = {int(k): _count(n) for k, n in by_hour.items() if str(int(k)) == k}
    _require(len(hours) == len(by_hour))
    histograms = [Counter({int(k): v for k, v in diag[name].items() if k != '0'})
                  for name in ('count_histogram', 'eligible_count_histogram')]
    current, shared, high = _bounds(*histograms, occupied, occupied - valid, hours, (valid, common, added))
    return dict(id=row['id'], valid=current, common=shared), high


def _majority(minutes, minimum, other):
    # A tied or minority bucket requires ceil(minimum/2) other rows.
    return max(0, minutes - other // ((minimum + 1) // 2))


def _summary(result, cross):
    body = {k: v for k, v in cross.items() if k != 'report_sha256'}
    _require(cross['report_sha256'] == gate_profile._profile_digest(body) == gate_cross.REVIEWED_SHA256
             and cross['profile_sha256'] == gate_profile.REVIEWED_PROFILE_SHA256
             and cross['gate'] == 'BLOCKED' and cross['author_clock_assumed'] is False
             and result['schema'] == 'C17_G13U_SUPPLY_AUDIT_V1' and result['status'] == 'COMPLETE_AUDIT_ONLY'
             and all(result[k] == 'NOT_RUN' for k in ('preprocessing', 'real_training', 'scoring', 'score_calibration'))
             and _same(result['candidate']['history_minutes'], [15, 30])
             and _count(result['unresolved_source_protocol']) == 0
             and _same(gate_cross_high.summarize(result), cross['high']))
    policies = result['policies']
    hu, hb = (_minutes(policies[p]['high_completion']['high_intervals']) for p in ('P_U', 'P_B'))
    diagnostics = result['unresolved']['segments']
    parts = []
    for key, row, diag, channel in zip((*_DEVELOPMENT, *_TEST), policies['P_U']['segments'],
                                       diagnostics, result['record_channels']['segments'], strict=True):
        _require(row['id'] == key and row['role'] == ('test' if key in _TEST else key))
        part, zero = _segment(row, diag, channel, hb - hu)
        parts.append(part)
    _require(len(parts) == 7 and parts[-1]['id'] == 'test_friday')

    def total(rows, key):
        return [sum(row[key][i] for row in rows) for i in range(2)]

    valid = total(parts, 'valid')
    eligible = sum(d['eligible_record_count'] for d in diagnostics)
    _require(eligible == _count(result['unresolved']['all_source']['eligible_record_count']))
    friday = cross['high']['friday']
    n, minimum = friday['added_high'], friday['minimum_per_minute']
    # The added T minutes contain only BENIGN and Attempted rows.
    other = friday['attempted_max'] + zero[1]
    _require(n == len(hb - hu) and friday['added_occupied'] <= zero[0] <= zero[1]
             and minimum * n == friday['rows_min'] > other)
    return dict(scope='NECESSARY_COUNT_BOUNDS_ONLY', segments=parts, valid=valid,
                test_valid=total(parts[3:], 'valid'), test_common=total(parts[3:], 'common'),
                eligible_in_invalid=[eligible-valid[1], eligible-valid[0]],
                friday=dict(added_high=n, occupied=friday['added_occupied'], zero_rows=zero,
                            rows_min=minimum*n, attempted_max=friday['attempted_max'],
                            nonzero_benign_min=minimum*n-other,
                            strict_majority_minutes_min=_majority(n, minimum, other)))


def summarize(result, cross):
    """Accept only the prechecked aggregate and its fixed joint report."""
    try:
        return _summary(result, cross)
    except (ArithmeticError, AttributeError, LookupError, TypeError, ValueError):
        raise ValueError(_ERROR) from None
