"""Cross-check the published G13U aggregate and report denominator sensitivity.

No source records or model inputs are opened. This module only audits the
frozen source-history population. All policies are unapproved alternatives.
Counts of disjoint input windows are packing maxima, not independent samples.
"""
from __future__ import annotations

from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import sys

if __package__:
    from .c17_g13u import POLICIES, payload, rules
else:
    from c17_g13u import POLICIES, payload, rules

_SOURCE = Path(__file__).resolve().parents[2] / 'docs/research/2026-10-24-c17-g13u-audit.json'
# Identity of the checked-in LF text, not of the ZIP or of any author checksum.
_DIGEST = '03369ffa2dbef4d867103d14e59352ecdaf44bd1d929dcf91fd74a1ae99d3a99'
_LABELS = ('normal', 'attack', 'unknown')
_DEVELOPMENT = ('train', 'validation', 'calibration')
_TEST = ('test_tuesday', 'test_wednesday', 'test_thursday', 'test_friday')
_WINDOWS = (15, 30)
_WIDTH = max(_WINDOWS) + 1  # Previous 30 plus the current minute.


def _require(condition):
    if not condition:
        raise ValueError('INCONSISTENT_SUPPLY')


def _count(n):
    _require(type(n) is int and 0 <= n <= 10080)
    return n


def _q99(n):
    """One-based ranks for linear interpolation; no score or threshold is read."""
    _require(_count(n) > 0)
    position = (n - 1) * Fraction(99, 100)
    lower = int(position) + 1
    weight = position - int(position)
    return dict(n=n, lower_rank=lower, upper_rank=lower + bool(weight),
                upper_weight=float(weight), max_strict_exceedances=n - lower)


def _disjoint(ends):
    # Earliest finish leaves at least as much room as any other first window.
    last = None
    count = 0
    for minute in sorted(ends):
        if last is None or minute - last >= _WIDTH * rules.MINUTE:
            last = minute
            count += 1
    return count


def _minutes(intervals, history=0):
    """Expand public minute runs only, trimming warm-up separately for each run."""
    _count(history)
    points = set()
    runs = []
    for run in intervals:
        start = rules._clock(run['start'])
        length = _count(run['minutes'])
        _require(length > 0 and start + length * rules.MINUTE == rules._clock(run['end']))
        points.update(start + i * rules.MINUTE for i in range(length))
        runs.append((start, length))
    # Validate the full clock first. Trimming can hide duplicate/overlapping
    # runs or turn an artificial split into an extra history reset.
    _require(payload._clock_intervals(points) == intervals)
    if not history:
        return points
    return {start + i * rules.MINUTE for start, length in runs for i in range(history, length)}


def _labels(row, total):
    values = {key: _count(row[key]) for key in _LABELS}
    _require(sum(values.values()) == total)
    return values


def _segment(s, key):
    test = key in _TEST
    _require(s['id'] == key and s['role'] == ('test' if test else key))
    valid = _minutes(s['valid_intervals'])
    _require(len(valid) == _count(s['input_valid']) > 0)
    days = {m.date().isoformat() for m in valid}
    _require(len(days) == 1)
    calendar = _count(s['calendar_minutes'])
    _require(calendar == len(valid) + _count(s['invalid_minutes']))
    previous = _labels(s, calendar)
    prior_normal = previous['normal']
    for window in _WINDOWS:
        h = s['history'][str(window)]
        selected = _minutes(s['valid_intervals'], window)
        _require(len(selected) == _count(h['input_valid']))
        labels = _labels(h['current_label_counts'], len(selected))
        _require(all(labels[k] <= previous[k] for k in _LABELS))
        eligible = _count(h['normal_eligible'])
        # Longer all-normal history implies eligibility for every shorter history.
        _require(eligible <= min(labels['normal'], prior_normal))
        if not test:
            _require(eligible == len(selected))
        prior_normal = eligible
        previous = labels
    _require(len(selected) == _count(s['common_input_valid']))
    _require(labels == _labels(s['common_label_counts'], len(selected)))
    full = _count(s['common_normal'])
    _require(full == h['normal_eligible'])
    eligible = _count(s['eligible_normal_supply'])
    _require(eligible == (labels['normal'] if test else full))
    # All development endpoints in this snapshot have complete normal histories.
    if not test:
        _require(full == len(selected))
    _require(s['normal_supply_rule'] == ('CURRENT_TRUTH_ON_COMMON_INPUT_VALID_HISTORY' if test
                                         else 'CURRENT_AND_HISTORY_ALL_NORMAL'))
    excluded = _count(s['common_attack_excluded_by_attempted'])
    _require(excluded == _count(s['common_attack_excluded_unknown']) <= labels['unknown'])
    _require(_count(s['common_attack_present']) == labels['attack'] + excluded)
    row = dict(calendar=calendar, input_valid=len(valid), h15=s['history']['15']['input_valid'],
               common=len(selected), **labels, eligible_normal=eligible, full_history_normal=full,
               high_normal=None, excluded_attack=excluded)
    return days.pop(), row, selected


def _check_day(day, rows):
    for field, key in [('calendar_minutes', 'calendar'), ('input_valid', 'input_valid'),
                       ('common_input_valid', 'common'), ('common_normal', 'full_history_normal'),
                       ('common_attack_excluded_unknown', 'excluded_attack')]:
        _require(_count(day[field]) == sum(row[key] for row in rows))
    _require(day['history_input_valid'] == {'15': sum(row['h15'] for row in rows),
                                            '30': day['common_input_valid']})
    _require(day['common_label_counts'] == {k: sum(row[k] for row in rows) for k in _LABELS})
    _require(_count(day['common_attack_present']) == sum(row['attack'] + row['excluded_attack'] for row in rows))
    _require(_count(day['test_common_current_normal']) == sum(row['normal'] for row in rows if 'day' in row))
    _require(_count(day['test_high_normal']) == sum(row['high_normal'] or 0 for row in rows))


def _coverage_loss(segments, days):
    """Partition calendar exclusions before comparing label policies on common minutes."""
    rows = []
    for s, day in zip(segments, days, strict=True):
        # The original audit puts every empty or tainted calendar minute in unknown.
        # Remove these once before attributing losses to warm-up or longer history.
        invalid = s['invalid_minutes']
        valid = {k: s[k] for k in _LABELS}
        valid['unknown'] -= invalid
        h15 = s['history']['15']['current_label_counts']
        first = {k: _count(valid[k] - h15[k]) for k in _LABELS}
        second = {k: _count(h15[k] - day[k]) for k in _LABELS}
        _require(invalid + sum(first.values()) + sum(second.values()) + day['common'] == day['calendar'])
        rows.append(dict(day=day['day'], invalid=invalid, warmup_to_h15=first, h15_to_common=second))
    total = {'invalid': sum(d['invalid'] for d in rows)}
    for step in ('warmup_to_h15', 'h15_to_common'):
        total[step] = {k: sum(d[step][k] for d in rows) for k in _LABELS}
    return dict(total=total, days=rows)


def _policy(policy, summary):
    _require(policy['policy_status'] == 'AUDIT_ONLY_NOT_ACCEPTED_LABEL_POLICY')
    high = policy['high_completion']
    # Q90 is taken over positive per-minute counts of completed training rows.
    cap = policy['segments'][0]['eligible_completed_records']
    _require(type(cap) is int and type(high['threshold']) in (int, float) and 0 < high['threshold'] <= cap)
    _require(high == summary['high_completion'])
    _require(high['quantile'] == 0.9 and high['interpolation'] == 'linear'
             and high['comparison'] == 'STRICTLY_GREATER' and high['unavailable_reason'] is None)
    intervals = high['high_intervals']
    high_points = _minutes(intervals)
    histogram = Counter(str(i['minutes']) for i in intervals)
    _require(histogram == summary['high_run_length_histogram'])
    stages, days, common, by_day = {}, [], {}, {}
    for key, segment in zip((*_DEVELOPMENT, *_TEST), policy['segments'], strict=True):
        date, row, selected = _segment(segment, key)
        common[key] = selected
        if key in _TEST:
            points = high_points & selected
            _require(len(points) <= row['normal'])
            row.update(day=date, high_normal=len(points), high_nonoverlap_windows=_disjoint(points))
            days.append(row)
        else:
            stages[key] = row
        by_day.setdefault(date, []).append(row)
    _require(len(by_day) == 5 and len(by_day[next(iter(by_day))]) == 3)
    _require(list(by_day) == sorted(by_day))
    for name, day in zip(by_day, policy['days'], strict=True):
        _require(name == day['day'])
        _check_day(day, by_day[name])

    test = {key: sum(d[key] for d in days) for key in days[0] if key != 'day'}
    stages['test'] = test
    _require(summary['test_common_input_valid'] == test['common'])
    _require(summary['test_common_current_labels'] == {k: test[k] for k in _LABELS})
    _require(high['training_eligible'] == stages['train']['eligible_normal'])
    _require(test['normal'] == high['test_normal'] == high['test_ordinary_normal'] + high['test_high_normal'])
    _require(len(high_points) == test['high_normal'] == high['test_high_normal'] > 0)
    overlap = high['unresolved_overlap']
    unresolved = _count(overlap['test_high_normal_with_unresolved'])
    other = _count(overlap['test_ordinary_normal_with_unresolved'])
    _require(unresolved <= len(high_points) and other <= high['test_ordinary_normal'])
    _require(unresolved + other == overlap['test_common_current_normal_with_unresolved'])
    group = dict(threshold=high['threshold'], minutes=len(high_points), ordinary_minutes=high['test_ordinary_normal'],
                 longest_run=max(i['minutes'] for i in intervals), episodes=len(intervals),
                 unresolved_minutes=unresolved, one_minute_pp=100 / len(high_points),
                 nonoverlap_windows=test['high_nonoverlap_windows'])
    # Day concentration of supply only. No data are discarded and no split changes.
    remaining = [dict(omitted_day=d['day'], **{k: test[k] - d[k] for k in (*_LABELS, 'high_normal')})
                 for d in days]
    losses = _coverage_loss(policy['segments'][len(_DEVELOPMENT):], days)
    result = dict(stages=stages, days=days, high=group, remaining_if_day_omitted=remaining, coverage_loss=losses)
    return result, common, high_points

def _exclusions(u, b, a):
    """P_U excluded minutes relative to P_B, checking the P_A endpoint too."""
    _require(b['unknown'] == a['unknown'] == b['excluded_attack'] == a['excluded_attack'] == 0)
    _require(u['common'] == b['common'] == a['common'])
    normal = b['normal'] - u['normal']
    attack = b['attack'] - u['attack']
    _require(u['normal'] == a['normal'] and a['attack'] == u['attack'] + u['unknown'])
    _require(normal >= 0 and attack == u['excluded_attack'] and normal + attack == u['unknown'])
    high = b['high_normal'] - u['high_normal']
    _require(0 <= high <= normal)
    return dict(normal=normal, attack=attack, unknown=u['unknown'], high_normal=high,
                attack_reference=b['attack'], normal_reference=b['normal'],
                attack_share=attack / b['attack'], normal_share=normal / b['normal'])


def _bound(u, extended):
    # For the same binary indicator on nested endpoints, the larger mean is
    # a weighted average of the smaller mean and the newly included group's mean.
    result = {}
    for key in ('normal', 'attack', 'high_normal'):
        _require(0 < u[key] <= extended[key])
        result[key] = dict(numerator=extended[key] - u[key], denominator=extended[key])
    return result


def _summarize(doc):
    source = doc['actual_result']
    decision = doc['decision']
    _require(source['schema'] == 'C17_G13U_SUPPLY_AUDIT_V1' and source['status'] == 'COMPLETE_AUDIT_ONLY')
    _require(source['population'] == 'HASH_BOUND_RELEASED_CSV_RECORDS')
    _require(source['score_alarm_rule'] == 'STRICTLY_GREATER' and source['score_calibration_quantile'] == 0.99)
    _require(source['candidate']['history_minutes'] == list(_WINDOWS))
    _require(source['model_common_valid_minutes'] is None and decision['Data_Gate'] == 'BLOCKED')
    _require(all(source[k] == 'NOT_RUN' for k in ('preprocessing', 'real_training', 'scoring', 'score_calibration')))
    _require(all(source[k] == 'NOT_APPROVED' for k in ('dataset_adoption', 'final_label_policy', 'production_migration')))
    _require(all(decision[k] == 'NOT_RUN' for k in ('real_training', 'real_scoring', 'score_threshold_calibration',
                                                     'formal_experiments')))
    _require(set(source['policies']) == set(POLICIES) == set(doc['policy_test_supply_summary']))
    policies, axes, high_points = {}, {}, {}
    for name in POLICIES:
        policies[name], axes[name], high_points[name] = _policy(
            source['policies'][name], doc['policy_test_supply_summary'][name])
    _require(axes['P_U'] == axes['P_B'] == axes['P_A'])
    _require(all(p['stages'][k] == policies['P_U']['stages'][k] for k in _DEVELOPMENT for p in policies.values()))
    _require(len({p['high']['threshold'] for p in policies.values()}) == 1)
    _require(high_points['P_U'] == high_points['P_A'] <= high_points['P_B'])
    daily = []
    for u, b, a in zip(*(policies[key]['days'] for key in ('P_U', 'P_B', 'P_A')), strict=True):
        _require(u['day'] == b['day'] == a['day'])
        daily.append(dict(day=u['day'], **_exclusions(u, b, a)))
    u, b, a = (policies[key]['stages']['test'] for key in ('P_U', 'P_B', 'P_A'))
    calibration = axes['P_U']['calibration']
    return dict(
        schema='G13U_AGGREGATE_SUPPLY_V1', scope='RELEASED_RECORD_HISTORY_SUPPLY_ONLY',
        source_sha256=_DIGEST, hash_basis='PUBLISHED_AUDIT_JSON_LF',
        gate=decision['Data_Gate'], formal_experiments=decision['formal_experiments'],
        model_common_valid_minutes=None, policies=policies,
        exclusions=dict(total=_exclusions(u, b, a), days=daily),
        calibration=dict(**_q99(len(calibration)), nonoverlap_windows=_disjoint(calibration)),
        leverage=dict(
            assumption='NESTED_SOURCE_LABEL_SETS_SAME_COMMON_MINUTES_AND_SAME_BINARY_ALARMS_ONLY',
            meaning='MAX_ABSOLUTE_BINARY_RATE_DIFFERENCE_NOT_MEASURED_RECOMPUTE_IF_POPULATION_CHANGES',
            P_U_to_P_B=_bound(u, b), P_U_to_P_A=_bound(u, a)),
    )


def load_supply() -> dict:
    """Load only the pinned public JSON. A missing or changed source fails closed."""
    try:
        with rules._local_file(_SOURCE).open('rb') as stream:
            data = stream.read(1024 * 1024).replace(b'\r\n', b'\n')
        _require(sha256(data).hexdigest() == _DIGEST)
        return _summarize(json.loads(data))
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError):
        raise ValueError('GATE_SUPPLY_UNAVAILABLE') from None


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    if argv in (['--help'], ['-h']):
        print(__doc__)
        return 0
    if argv:
        print('GATE_SUPPLY_NO_ARGUMENTS_EXPECTED', file=sys.stderr)
        return 2
    try:
        print(json.dumps(load_supply(), indent=2, allow_nan=False))
    except (ValueError, OSError):
        print('GATE_SUPPLY_UNAVAILABLE', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
