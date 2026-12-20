"""Check observed test occupancy against the pinned joint minute constraints.

The caller seals the raw package and checks the registered G13U segment axes
and sources. In this reviewed pair, G13U valid minutes containing protocol 0
are the difference from G12. Tainted buckets stay outside both valid sets.
"""
from collections import Counter

from traffic_anomaly import release_inputs
from traffic_anomaly.release_minute_contract import _same

from . import gate_cross, gate_profile

_ERROR = 'GATE_POPULATION_CROSS_MISMATCH'
_CLASSES = {('normal', 'normal', 'normal'): 'N', ('attack', 'attack', 'attack'): 'A',
            ('unknown', 'normal', 'attack'): 'T', ('unknown', 'attack', 'attack'): 'X'}


def _require(condition):
    if not condition:
        raise ValueError(_ERROR)


def _measure(minutes, segments):
    times, owners, _ = release_inputs._axis(segments)
    _require(times == minutes.timestamps)
    valid, labels = minutes.source_valid, minutes.label_kinds
    common = release_inputs._eligible(times, owners, valid, (True,) * len(times), 30)
    clean = [release_inputs._eligible(times, owners, valid, tuple(row[p] == 'normal' for row in labels), 15)
             for p in (0, 1)]

    def occupied(indices):
        cells = Counter(_CLASSES[labels[i]] for i in indices if minutes.values[i][8] > 0)
        return [cells[k] for k in gate_cross._KEYS]

    days = []
    for j, segment in enumerate(segments):
        if segment.role == 'test':
            current = [i for i, owner in enumerate(owners) if owner == j and valid[i]]
            warm = [i for i in current if not common[i]]
            # y counts clean H15-only endpoints including the current minute,
            # regardless of occupancy. An isolated minute cannot be an endpoint.
            y = [sum(mask[i] for i in warm) for mask in clean]
            days.append(dict(day=segment.start.date().isoformat(), valid_occupied=occupied(current),
                             common_occupied=occupied(i for i in current if common[i]), warm=occupied(warm) + y))
    return days


def _compare(rows, report):
    _require(len(rows) == len(report['days']) == 4)
    for row, day in zip(rows, report['days'], strict=True):
        valid, common, warm = row['valid_occupied'], row['common_occupied'], row['warm']
        _require(row['day'] == day['day'] and _same(valid, day['valid_occupied'])
                 and any(_same(common, option) for option in day['common_occupied'])
                 and any(_same(warm, option[:6]) for option in day['warm_options']))
        _require([v - w for v, w in zip(valid, warm[:4], strict=True)] == common)
    # Reapply gate_cross._joint's two margins to the observed combination.
    # All nine retained combinations in this release remain admissible.
    for index, field in ((0, 'warm_normal_occupied'), (2, 'warm_attempted_only_occupied')):
        _require(_same(sum(row['warm'][index] for row in rows), report[field]))
    totals = list(map(sum, zip(*(row['common_occupied'] for row in rows), strict=True)))
    _require(any(_same(totals, option) for option in report['common_occupied']))
    _, a, t, x = totals
    _require(any(_same([a, t+x], pair) for pair in report['pu_pairs']))


def verify(minutes, segments, profile_sha256):
    """Require compatibility only, after verify_population's pinned source checks."""
    try:
        report = gate_cross.load_report()
        _require(profile_sha256 == report['profile_sha256'] == gate_profile.REVIEWED_PROFILE_SHA256)
        _require(report['report_sha256'] == gate_cross.REVIEWED_SHA256
                 and report['class_order'] == list(gate_cross._KEYS)
                 and report['pu_order'] == ['attack', 'unknown']
                 and report['warm_columns'] == [*gate_cross._KEYS, 'y_u', 'y_b', 'local_count'])
        _compare(_measure(minutes, segments), report)
    except Exception:
        raise ValueError(_ERROR) from None
