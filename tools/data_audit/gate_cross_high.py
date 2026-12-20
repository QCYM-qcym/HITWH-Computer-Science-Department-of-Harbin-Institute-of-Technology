"""Row-count bounds for the extra P_B high minutes in the pinned G13U audit.

The projection is conditional on the published policy and occupancy checks.
No author time windows, inferred event order or source records are used.
"""
from collections import Counter
from math import floor

from traffic_anomaly.release_minute_contract import _same

from . import gate_profile
from .gate_supply import _TEST, _count, _minutes, _segment

_ERROR = 'GATE_CROSS_HIGH_MISMATCH'
_ATTEMPT = ('Botnet - Attempted', '1')


def _require(condition):
    if not condition:
        raise ValueError(_ERROR)


def _high(policy, occupied):
    high = policy['high_completion']
    _, train, _ = _segment(policy['segments'][0], 'train')
    _require(policy['policy_status'] == 'AUDIT_ONLY_NOT_ACCEPTED_LABEL_POLICY'
             and high['threshold'] == 1687.8 and high['comparison'] == 'STRICTLY_GREATER'
             and high['quantile'] == 0.9 and high['interpolation'] == 'linear'
             and high['unavailable_reason'] is None
             and high['interpolation_implementation'] == 'EXACT_DECIMAL_WEIGHTS_ON_INTEGER_COUNTS'
             and _count(high['training_eligible']) == train['eligible_normal'] > 0)
    points = _minutes(high['high_intervals'])
    total = normal = 0
    for key, day, row in zip(_TEST, policy['days'][1:], policy['segments'][3:], strict=True):
        date, values, common = _segment(row, key)
        n = values['normal']
        selected = points & common
        _require(date == day['day']
                 and n == _count(day['test_common_current_normal'])
                 and len(selected) == _count(day['test_high_normal']) <= n <= len(common))
        total += len(selected)
        normal += n
    overlap = high['unresolved_overlap']
    ordinary = _count(high['test_ordinary_normal'])
    other = _count(overlap['test_ordinary_normal_with_unresolved'])
    _require(total == _count(high['test_high_normal']) == len(points)
             and normal == _count(high['test_normal']) == total + ordinary and other <= ordinary
             and len(points & occupied) == _count(overlap['test_high_normal_with_unresolved'])
             == _count(overlap['test_common_current_normal_with_unresolved']) - other)
    return points


def _attempt_rows(source, channel, rows):
    """Verify the only attempted combination, accounting for off-segment rows."""
    pairs = gate_profile._pairs(source['label_category_counts'])
    labels, categories = Counter(), Counter()
    for (label, category), n in pairs.items():
        kinds, attempted, _, error = gate_profile.csv._labels(label, category)
        _require(error is None and attempted == ((label, category) == _ATTEMPT)
                 and (kinds[2] == 'normal') == (label == 'BENIGN'))
        labels[label] += n
        categories[category] += n
    _require(source['file_id'] == 'input_5' and _same(source['rows'], sum(labels.values()))
             and _same(source['source_labels'], dict(labels))
             and _same(source['source_attempted_categories'], dict(categories)))
    outside = source['rows'] - source['in_candidate_ranges']
    eligible = source['eligible_completed_records']
    crossed = _count(source['flow_reasons']['cross_partition'])
    _require(type(outside) is int and 0 <= outside == source['flow_reasons']['outside_candidate_ranges']
             and type(eligible) is int and source['in_candidate_ranges'] == eligible + crossed
             and channel['id'] == 'test_friday' and channel['excluded_records'] == crossed
             and _same(channel['raw_completed_records'], source['in_candidate_ranges'])
             and _same(channel['eligible_completed_records'], eligible))
    labels['BENIGN'] -= outside
    categories['-1'] -= outside
    for row in rows:
        _require(_same(row['raw_completed_records'], source['in_candidate_ranges'])
                 and _same(row['eligible_completed_records'], source['eligible_completed_records'])
                 and _same(row['source_labels'], dict(labels))
                 and _same(row['source_attempted_categories'], dict(categories)))
    return pairs[_ATTEMPT]


def _summary(result):
    _require(not result['label_anomalies'] and len(result['files']) == 5)
    policies = [result['policies'][name] for name in ('P_U', 'P_B', 'P_A')]
    _, b, a = policies
    mixed = []
    for i, day in enumerate(a['days'][1:], 3):
        row = a['segments'][i]
        n = _count(row['mixed'])
        _require(day['day'] == f'2017-07-{i+1:02}' and row['role'] == 'test'
                 and all(_count(item[key]) == n for item in (row, day) for key in ('attack_present', 'attack'))
                 and all(_count(item['attack_present_unknown']) == 0 for item in (row, day))
                 and n <= _count(row['input_valid']) and _count(row['unknown']) == _count(row['invalid_minutes']))
        mixed.append(n)
    _require(len(mixed) == 4)
    occupied = _minutes(result['unresolved']['all_source']['occupied_intervals'])
    hu, hb, ha = (_high(policy, occupied) for policy in policies)
    added = hb - hu
    friday = [policy['segments'][6] for policy in policies]
    fu, fb, fa = friday
    common = _minutes(fa['valid_intervals'], 30)
    friday_occupied = _minutes(result['unresolved']['segments'][6]['occupied_intervals'])
    _require(hu == ha < hb and added <= common and common & occupied == common & friday_occupied
             and all(row['valid_intervals'] == fa['valid_intervals'] for row in friday)
             and len(added) <= fb['common_label_counts']['normal'] - fu['common_label_counts']['normal'])
    # B adds Attempted-only minutes to U normals. Mixed == attack under
    # A means every such minute also contains at least one BENIGN row.
    attempted = _count(fa['attempted'])
    _require(_count(fu['attempted']) == _count(fb['attempted']) == attempted
             == _count(fu['unknown']) - _count(fu['invalid_minutes'])
             == fa['attack'] - _count(fu['attack'])
             and _count(fu['normal']) == _count(fa['normal'])
             and len(added) <= _count(fb['normal']) - fu['normal']
             == fa['attack'] - _count(fb['attack']) <= attempted)
    rows = _attempt_rows(result['files'][4], result['record_channels']['segments'][6], friday)
    threshold = b['high_completion']['threshold']
    minimum = floor(threshold) + 1
    total = len(added) * minimum
    # Reserve at least one attempted record for each other attempted minute.
    cap = rows - (attempted - len(added))
    _require(len(added) <= cap and total <= fa['eligible_completed_records'])
    return dict(p_a_mixed_attack_minutes=mixed,
                friday=dict(threshold=threshold, minimum_per_minute=minimum, added_high=len(added),
                            added_occupied=len(added & occupied), attempted_minutes=attempted,
                            attempted_rows=rows, attempted_label=_ATTEMPT[0], attempted_category=_ATTEMPT[1],
                            rows_min=total, attempted_max=cap, benign_min=max(len(added), total - cap)))


def summarize(result):
    try:
        return _summary(result)
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, ArithmeticError):
        raise ValueError(_ERROR) from None
