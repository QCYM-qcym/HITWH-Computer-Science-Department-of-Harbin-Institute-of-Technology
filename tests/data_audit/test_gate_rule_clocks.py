"""Invented clocks and public rule projections only, without author code."""
from copy import deepcopy
from decimal import Inexact, localcontext
import json
from pathlib import Path

import pytest

from tools.data_audit import gate_rule_clocks as clocks


@pytest.mark.parametrize('key,total,distinct,shared,pairs,rules', [
    ('calls', 51, 26, 24, 47, 43), ('previous', 50, 25, 22, 41, 37),
])
def test_public_rule_projections(key, total, distinct, shared, pairs, rules):
    path = Path(__file__).resolve().parents[2] / 'docs/research/2026-12-21-author-rule-fields.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    report = clocks.compare(data['web'], data[key])
    assert report['clock'] == dict(endpoints=104, exact=92, malformed=3, disagree=9, inverted_pairs=2)
    assert report['pairs'] == dict(web=52, calls=total, web_distinct=26, call_distinct=distinct,
                                   common_distinct=shared, common=pairs, web_only=52-pairs, call_only=total-pairs)
    assert report['rules'] == dict(common=rules, web_only=52-rules, call_only=total-rules)
    sections = report['sections']
    assert sections['11.3'] == dict(malformed=[42, 43, 45], duplicate_rows=[43],
                                    pair_unmatched=[43], rule_unmatched=[43, 46, 47])
    assert sections['3']['inverted_pairs'] == [7, 8]
    assert sections['6'] == dict(rule_unmatched=[22, 23])
    assert sections['5'].get('pair_unmatched', []) == ([] if key == 'calls' else list(range(14, 20)))


def _web(section='2', label='invented', category='-1'):
    return [section, label, category, '1970-01-01 00:00:01', '1',
            '1970-01-01 00:00:01.000000001', '1.000000001']


def _call(label='invented', category='-1'):
    return ['thursday', label, category, '1000000000', '1000000001', 0, 0]


def test_exact_nanoseconds_are_independent_of_decimal_context_and_locale():
    web = [_web(), _web()]
    web[1][3:7] = ['2017-07-05 14:20:08.915718', '1499264408.915718000',
                    '2017-07-05 14:20:08.915718001', '1499264408.915718001']
    calls = [_call(), _call()]
    calls[1][3:5] = ['1499264408915718000', '1499264408915718001']
    before = deepcopy((web, calls))
    with localcontext() as context:
        context.prec = 1
        context.traps[Inexact] = True
        report = clocks.compare(web, calls)
    assert (web, calls) == before
    assert report['clock'] == dict(endpoints=4, exact=4, malformed=0, disagree=0, inverted_pairs=0)
    assert report['sections'] == {} and report['rules']['common'] == 2
    assert json.loads(json.dumps(report, allow_nan=False)) == report


def test_display_typo_short_unix_seconds_and_wrong_digit_are_not_repaired():
    rows = [_web('11.3'), _web('3'), _web('4'), _web('5')]
    rows[0][5] = '1970-01-01 00:00.01.000000001'
    rows[1][6] = '0.000000001'
    rows[2][5] = '1970-01-01 00:00:01.000000002'
    rows[3][3] = '1970-02-30 00:00:00'
    report = clocks.compare(rows, [_call()] * 3)
    assert report['clock'] == dict(endpoints=8, exact=4, malformed=2, disagree=2, inverted_pairs=1)
    assert report['pairs']['common'] == report['rules']['common'] == 3
    assert report['sections'] == {
        '11.3': {'malformed': [1]}, '4': {'disagree': [3]}, '5': {'malformed': [4]},
        '3': {'disagree': [2], 'inverted_pairs': [2], 'pair_unmatched': [2], 'rule_unmatched': [2]},
    }


def test_matching_is_multiset_based_and_literal_without_condition_inference():
    web = [_web('11.3'), _web('11.3'), _web('6', 'short -', '2'), _web('8', 'name', '0')]
    calls = [_call(), _call('short - Attempted', '2'), _call('name', '1')]
    calls[0][5:] = [1, 1]
    result = clocks.compare(web, calls)
    assert result == clocks.compare(web, calls[::-1])
    assert result['pairs'] == dict(web=4, calls=3, web_distinct=1, call_distinct=1,
                                   common_distinct=1, common=3, web_only=1, call_only=0)
    assert result['rules'] == dict(common=1, web_only=3, call_only=2)
    assert result['sections']['11.3'] == dict(duplicate_rows=[2], rule_unmatched=[2])
    assert result['sections']['6'] == dict(rule_unmatched=[3])
    assert result['sections']['8'] == dict(pair_unmatched=[4], rule_unmatched=[4])


@pytest.mark.parametrize('source,index,value', [
    ('web', 0, 'private-example'), ('web', 4, '1e0'), ('web', 6, '1.0000000001'),
    ('web', 3, None), ('web', 4, 'Infinity'), ('web', 4, '９'), ('web', 4, '1' * 128),
    ('call', 3, '1.0'), ('call', 4, '+1'), ('call', 5, True), ('call', 6, 2),
])
def test_invalid_projections_do_not_echo_input(source, index, value):
    row, call = _web(), _call()
    (row if source == 'web' else call)[index] = value
    with pytest.raises(ValueError, match='^GATE_RULE_CLOCKS_MISMATCH$'):
        clocks.compare([row], [call])
