"""Compatibility of pinned author call fields and published row aggregates.

An unobserved rule pair need not be invalid. Endpoint counts describe
overlap within a minute, not attribution to a call, flow or source row.
"""
from __future__ import annotations

from collections import Counter

from traffic_anomaly import _release_csv as csv
from traffic_anomaly.release_minute_contract import _same
from . import gate_days, gate_profile, gate_supply
from .c17_g13u import POLICIES

_ERROR = 'GATE_RULE_PAIRS_MISMATCH'
_DAYS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday')


def _require(condition):
    if not condition:
        raise ValueError(_ERROR)


def _rules(calls):
    _require(type(calls) is list and len(calls) == 51)
    rules = {day: Counter() for day in _DAYS}
    for call in calls:
        _require(type(call) is list and len(call) == 7 and all(type(v) is str for v in call[:5]))
        day, label, category, start, end, *flags = call
        _require(all(len(t) == 19 and t.isascii() and t.isdecimal() for t in (start, end)) and start < end)
        _require(all(type(flag) is int and flag in (0, 1) for flag in flags))
        _, attempted, attack, error = csv._labels(label, category)
        _require(error is None and (attack or attempted))
        rules[day][label, category] += 1
    _require([pairs.total() for pairs in rules.values()] == [0, 6, 20, 18, 7])
    return rules


def _common(result, i, source):
    # The four test dates have one segment each, so the daily policy
    # comparison must use identical endpoint sets within each date.
    rows, endpoint_sets, date = [], [], source['day']
    for policy in POLICIES:
        ledger = result['policies'][policy]
        day = ledger['days'][i]
        segment = ledger['segments'][i + 2]
        stamp, row, points = gate_supply._segment(segment, 'test_' + _DAYS[i])
        _require(stamp == day['day'] == date and _same(segment['common_label_counts'], day['common_label_counts']))
        if policy == 'P_U':
            _require(row['unknown'] <= gate_supply._count(segment['attempted']) <= source['attempted']
                     and _same(segment['label_incomplete'], segment['attempted']))
        high = gate_supply._minutes(ledger['high_completion']['high_intervals'])
        row.update(day=date, high_normal=len(points & high))
        gate_supply._check_day(day, [row])
        rows.append(row)
        endpoint_sets.append(points)
    _require(endpoint_sets[0] == endpoint_sets[1] == endpoint_sets[2])
    removed = gate_supply._exclusions(*rows)
    return dict(u_normal=rows[0]['normal'], u_attack=rows[0]['attack'],
                only_attempted=removed['normal'], both=removed['attack'])


def _check(old, cfg, result, calls):
    legacy = old['minute_audit']
    days = gate_days.summarize(old, cfg, result)
    _require(all([d['day'] for d in p['days']] == [d['day'] for d in days] for p in result['policies'].values()))
    rules = _rules(calls)
    size, classes = gate_profile._vocabulary(cfg, result)
    _require((size, classes) == gate_profile._vocabulary(cfg, legacy))
    _require(gate_profile._pairs(result['label_category_counts']) ==
             gate_profile._pairs(legacy['label_category_counts']))
    reports, unobserved, common = [], [], Counter()
    for i, (weekday, day, prior, file) in enumerate(zip(
            _DAYS, days, legacy['files'], result['files'], strict=True)):
        _require(cfg['expected_input_order'][i] == weekday + '.csv' and prior['file_id'] == file['file_id']
                 and _same(prior['rows'], file['rows']))
        pairs = gate_profile._pairs(file['label_category_counts'])
        _require(pairs == gate_profile._pairs(prior['label_category_counts']))
        labels, categories = Counter(), Counter()
        for (label, category), n in pairs.items():
            labels[label] += n
            categories[category] += n
        _require(dict(labels) == file['source_labels'] and dict(categories) == file['source_attempted_categories'])
        observed = set(pairs) - {('BENIGN', '-1')}
        _require(observed <= rules[weekday].keys())
        unobserved.extend([weekday, *pair] for pair in sorted(rules[weekday].keys() - observed))
        attempted = {k: n for k, n in pairs.items() if k[1] != '-1'}
        _require(sum(attempted.values()) == day['attempted'])
        groups = _common(result, i, day) if i else None
        if groups:
            common.update(groups)
        reports.append(dict(day=day['day'], weekday=weekday, rows=day['rows'], calls=rules[weekday].total(),
                            rule_pairs=len(rules[weekday]), observed_rule_pairs=len(observed),
                            attempted_pairs=len(attempted), attempted_rows=day['attempted'], common=groups))
        if weekday == 'friday':
            ((label, category), n), = attempted.items()
            friday = dict(label=label, category=category, rows=n)
    totals = {k: sum(d[k] for d in reports) for k in (
        'rows', 'calls', 'rule_pairs', 'observed_rule_pairs', 'attempted_pairs', 'attempted_rows')}
    _require(totals['attempted_rows'] == classes['attempted'] and totals['observed_rule_pairs'] + 1 == size
             and totals['rule_pairs'] == len(set().union(*rules.values())) == 45)
    return dict(days=reports, unobserved=unobserved, totals=dict(totals, observed_pairs=size, common=dict(common)),
                friday_attempted=friday)


def summarize(old, cfg, result, calls):
    """Use already pinned I1, G13U and call fields. No file access or code execution."""
    try:
        return _check(old, cfg, result, calls)
    except (ValueError, KeyError, AttributeError, TypeError, IndexError, ArithmeticError):
        raise ValueError(_ERROR) from None
