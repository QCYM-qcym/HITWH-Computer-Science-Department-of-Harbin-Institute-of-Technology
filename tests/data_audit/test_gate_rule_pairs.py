"""Pinned marginal checks plus in-memory counterexamples, no source rows."""
from copy import deepcopy
import json

import pytest

from tools.data_audit import gate_profile, gate_rule_pairs


@pytest.fixture
def inputs():
    old, cfg, audit, _ = gate_profile.read_evidence()
    data = gate_profile.ROOT / '2026-12-21-author-rule-fields.json'
    return old, cfg, audit['actual_result'], json.loads(data.read_text(encoding='utf-8'))['calls']


def reject(inputs):
    with pytest.raises(ValueError, match='^GATE_RULE_PAIRS_MISMATCH$') as error:
        gate_rule_pairs.summarize(*inputs)
    assert error.value.__suppress_context__


def test_daily_source_rows_and_test_minutes_are_distinct(inputs):
    before = deepcopy(inputs)
    report = gate_rule_pairs.summarize(*inputs)
    assert before == inputs
    assert report == json.loads(json.dumps(report, allow_nan=False))
    assert report['totals'] == dict(rows=2099976, calls=51, rule_pairs=45, observed_rule_pairs=38,
        observed_pairs=39, attempted_pairs=23, attempted_rows=11979,
        common=dict(u_normal=1128, u_attack=266, only_attempted=293, both=144))
    assert [r['calls'] for r in report['days']] == [0, 6, 20, 18, 7]
    assert [r['attempted_rows'] for r in report['days']] == [0, 39, 5876, 1997, 4067]
    assert [r['attempted_pairs'] for r in report['days']] == [0, 3, 10, 9, 1]
    assert report['days'][0]['common'] is None
    assert [r['common']['both'] for r in report['days'][1:]] == [6, 48, 50, 40]
    assert report['days'][-1]['common'] == dict(u_normal=67, u_attack=67, only_attempted=276, both=40)
    assert report['friday_attempted'] == dict(label='Botnet - Attempted', category='1', rows=4067)
    assert {tuple(row) for row in report['unobserved']} == {
        ('tuesday', 'SSH-Patator - Attempted', '0'), ('wednesday', 'DoS Hulk - Attempted', '3'),
        ('wednesday', 'Heartbleed - Attempted', '0'), ('wednesday', 'DoS Slowhttptest - Attempted', '2'),
        ('wednesday', 'DoS Slowloris - Attempted', '6'), ('friday', 'DDoS - Attempted', '0'),
        ('friday', 'Botnet - Attempted', '0')}


def test_swapping_joint_frequencies_preserves_marginals_but_conflicts_with_calls(inputs):
    old, cfg, result, _ = inputs
    before = gate_profile._vocabulary(cfg, result)
    for release in (old['minute_audit'], result):
        for owner in (release, release['files'][2]):
            counts = gate_profile._pairs(owner['label_category_counts'])
            for code, delta in (('4', 1), ('0', -2), ('6', 1)):
                counts['DoS Hulk - Attempted', code] += delta
                counts['DoS Slowhttptest - Attempted', code] -= delta
            owner['label_category_counts'] = [dict(label=k, attempted_category=c, rows=n)
                                               for (k, c), n in sorted(counts.items()) if n]
    assert gate_profile._vocabulary(cfg, result) == before
    reject(inputs)


def test_changing_only_old_joint_counts_preserves_old_marginals(inputs):
    old, cfg, result, _ = inputs
    legacy = old['minute_audit']
    for owner in (legacy, legacy['files'][2]):
        for row in owner['label_category_counts']:
            if row['label'] == 'DoS Hulk - Attempted':
                row['rows'] += -1 if row['attempted_category'] == '4' else 1
            if row['label'] == 'DoS Slowloris - Attempted':
                row['rows'] += {'0': -1, '4': 1}.get(row['attempted_category'], 0)
    assert gate_profile._vocabulary(cfg, legacy) == gate_profile._vocabulary(cfg, result)
    reject(inputs)


@pytest.mark.parametrize('change', [
    'daily_old', 'all_old', 'joint', 'pair_duplicate', 'date', 'wrong_day', 'malformed_flag',
    'precision', 'unknown_label', 'bad_category', 'short', 'unknown_endpoint', 'overlap',
    'prior_rows', 'incomplete', 'attempted_too_few', 'weekly_boundary',
])
def test_incompatible_evidence_cannot_pass(inputs, change):
    old, _, result, calls = inputs
    previous = old['minute_audit']
    if change == 'daily_old':
        previous['files'][3]['label_category_counts'][0]['rows'] -= 1
    elif change == 'all_old':
        previous['label_category_counts'][0]['rows'] += 1
    elif change == 'joint':
        result['files'][2]['label_category_counts'][1]['rows'] = True
    elif change == 'pair_duplicate':
        result['label_category_counts'].append(result['label_category_counts'][0])
    elif change == 'date':
        result['policies']['P_A']['days'][1]['day'] = '2017-07-05'
    elif change == 'wrong_day':
        calls[0][0], calls[6][0] = calls[6][0], calls[0][0]
    elif change == 'malformed_flag':
        calls[0][-1] = False
    elif change == 'precision':
        calls[0][3] = float(calls[0][3])
    elif change == 'unknown_label':
        next(row for row in calls if row[1] == 'Heartbleed - Attempted')[1] = 'private'
    elif change == 'bad_category':
        calls[0][2] = '1'
    elif change == 'short':
        calls.pop()
    elif change == 'prior_rows':
        previous['files'][1]['rows'] = float(previous['files'][1]['rows'])
    elif change == 'incomplete':
        result['policies']['P_U']['segments'][-1]['label_incomplete'] += 1
    elif change == 'attempted_too_few':
        result['policies']['P_U']['segments'][-1].update(attempted=315, label_incomplete=315)
    elif change == 'weekly_boundary':
        result['policies']['P_B']['days'].append(result['policies']['P_B']['days'][-1])
    elif change == 'unknown_endpoint':
        result['policies']['P_U']['days'][-1]['common_label_counts']['unknown'] -= 1
    else:
        result['policies']['P_U']['segments'][-1]['common_attack_excluded_by_attempted'] -= 1
    reject(inputs)
