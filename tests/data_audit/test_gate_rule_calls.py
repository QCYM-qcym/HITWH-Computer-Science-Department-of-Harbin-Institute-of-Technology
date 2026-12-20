"""Invented, non-executable fixtures for the notebook constant projection."""
from copy import deepcopy
from pathlib import Path

import pytest


# Interface names only. Deliberately no imported notebook implementation.
_SIGNATURE = (
    'def label_flows(df, label, attack_start_time_nanoseconds, attack_end_time_nanoseconds, '
    'src_ip_list=None, dst_ip_list=None, src_port_list=None, dst_port_list=None, '
    'additional_filters=[], attempted_category=-1, payload_filter=False):\n'
    '    raise AssertionError("must never be called")\n'
)
_DAYS = ('tuesday', 'wednesday', 'thursday', 'friday')


def _notebook(wednesday):
    cells = [dict(cell_type='code', source=[]) for _ in range(8)]
    cells[0]['source'] = ['raise AssertionError("must never execute")\n']
    cells[1]['source'] = _SIGNATURE.splitlines(keepends=True)
    cells[2]['source'] = ['# label_flows(ignored)\n', 'text = "label_flows(ignored)"\n']
    expected = []
    for i, (day, count) in enumerate(zip(_DAYS, (6, wednesday, 18, 7), strict=True)):
        frame = day + '_df'
        for j in range(count):
            ns = (1499126400 + i * 86400 + count - j) * 10**9 + 1
            label = 'DDoS - Attempted' if j % 2 else 'DDoS'
            opts = ', attempted_category=0, payload_filter=True' if j % 2 else ''
            if j % 3:
                opts += f', additional_filters=[~{frame}["Protocol"].isin([1, 2])]'
            cells[i + 3]['source'].append(
                f'label_flows({frame}, {label!r}, {ns}, {ns+998}, ["hidden-a"], ["hidden-b"]{opts})\n')
            expected.append([day, label, '0' if j % 2 else '-1', str(ns), str(ns+998), j % 2, int(j % 3 != 0)])
    return dict(nbformat=4, cells=cells), expected


@pytest.mark.parametrize('count', [19, 20])
def test_two_layouts_keep_cell_order_and_exact_decimal_nanoseconds(count, monkeypatch):
    from tools.data_audit import gate_rule_calls

    source, expected = _notebook(count)
    original = deepcopy(source)
    monkeypatch.setattr(Path, 'open', lambda *a, **kw: pytest.fail('file access'))
    observed = gate_rule_calls.extract(source)
    assert source == original and observed == expected
    assert all(type(row[5]) is int and type(row[6]) is int for row in observed)
    assert 'hidden' not in str(observed)
    assert all(int(row[4]) - int(row[3]) == 998 for row in observed)


@pytest.mark.parametrize('issue', [
    'schema', 'empty', 'missing_definition', 'shadow', 'default', 'wrong_flag_default', 'malformed',
    'not_code', 'nested', 'extra_nested', 'expression', 'attribute', 'alias', 'keyword_unpack',
    'keyword_duplicate', 'unexpected_keyword', 'positional_unpack', 'source_expression', 'nonliteral_label',
    'unknown_label', 'nonliteral_start', 'negative', 'boolean_ns', 'floating', 'inverted', 'wrong_day',
    'wrong_frame', 'category_bool', 'category_string', 'class_conflict', 'payload_integer',
    'payload_missing', 'complex_filter', 'wrong_frame_filter', 'filter_not_list', 'nonliteral_port',
    'missing_call', 'other_function', 'malformed_port', 'qualified_selector',
    'extra_assignment', 'nonliteral_default', 'ambiguous_minus', 'extra_false_flag',
])
def test_unsupported_structure_stops_without_partial_projection_or_echo(issue):
    from tools.data_audit import gate_rule_calls

    book, expected = _notebook(20)
    cells = book['cells']
    first = cells[3]['source']
    stamp = expected[0][3]
    if issue == 'schema':
        book = None
    elif issue == 'empty':
        cells.pop()
    elif issue == 'missing_definition':
        cells[1]['source'] = []
    elif issue == 'shadow':
        cells[3]['source'].insert(0, 'label_flows = other\n')
    elif issue == 'default':
        cells[1]['source'] = [_SIGNATURE.replace('=-1', '=0')]
    elif issue == 'wrong_flag_default':
        cells[1]['source'] = [_SIGNATURE.replace('=False', '=0')]
    elif issue == 'nonliteral_default':
        cells[1]['source'] = [_SIGNATURE.replace('=-1', '=default')]
    elif issue == 'ambiguous_minus':
        cells[1]['source'] = [_SIGNATURE.replace('=-1', '=-True')]
    elif issue == 'extra_assignment':
        first.append('other.label_flows = other\n')
    elif issue == 'malformed':
        first[0] = 'label_flows(\n'
    elif issue == 'not_code':
        cells[3]['cell_type'] = 'markdown'
    elif issue == 'nested':
        first[0] = 'if True:\n    ' + first[0]
    elif issue == 'extra_nested':
        cells[2]['source'].append('def other():\n    ' + first[0])
    elif issue == 'expression':
        first[0] = 'x = ' + first[0]
    elif issue == 'attribute':
        first[0] = 'm.' + first[0]
    elif issue == 'alias':
        first.append('other = label_flows\n')
    elif issue == 'missing_call':
        cells[6]['source'].pop()
    elif issue == 'wrong_frame_filter':
        first[1] = first[1].replace('~tuesday_df', '~other_df')
    elif issue == 'payload_missing':
        first[1] = first[1].replace(', payload_filter=True', '')
    elif issue == 'source_expression':
        first[0] = first[0].replace('["hidden-a"]', '[unknown()]')
    elif issue == 'payload_integer':
        first[1] = first[1].replace('=True', '=1')
    elif issue in ('category_bool', 'category_string'):
        first[1] = first[1].replace('=0,', '=False,' if issue == 'category_bool' else "='0',")
    else:
        changes = {
            'keyword_unpack': ('])', '], **options)'),
            'keyword_duplicate': ('])', '], payload_filter=True, payload_filter=False)'),
            'unexpected_keyword': ('])', '], other=True)'),
            'positional_unpack': ('tuesday_df,', '*args,'),
            'nonliteral_label': ("'DDoS'", 'label'), 'unknown_label': ("'DDoS'", "'hidden'"),
            'nonliteral_start': (stamp, stamp + '+0'), 'negative': (stamp, '-' + stamp),
            'boolean_ns': (stamp, 'True'), 'floating': (stamp, stamp + '.0'),
            'inverted': (stamp, str(int(stamp) + 2000)), 'wrong_day': (stamp, str(int(stamp) - 86400 * 10**9)),
            'wrong_frame': ('tuesday_df', 'wednesday_df'), 'class_conflict': ('])', '], attempted_category=1)'),
            'complex_filter': ('])', '], additional_filters=[unknown()])'),
            'filter_not_list': ('])', '], additional_filters=foo)'),
            'nonliteral_port': ('])', '], src_port_list=[unknown()])'),
            'malformed_port': ('])', '], src_port_list=[True])'),
            'qualified_selector': ('])', '], additional_filters=[other.allow()])'),
            'extra_false_flag': ('])', '], payload_filter=False)'),
            'other_function': ('label_flows', 'another_function'),
        }
        first[0] = first[0].replace(*changes[issue])
    with pytest.raises(ValueError, match='^GATE_RULE_CALLS_MISMATCH$') as exc:
        gate_rule_calls.extract(book)
    assert exc.value.__suppress_context__
