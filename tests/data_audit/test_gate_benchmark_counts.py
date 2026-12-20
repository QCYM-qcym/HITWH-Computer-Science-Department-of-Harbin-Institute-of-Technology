"""Independent arithmetic on published cell counts only."""
from collections import Counter
from copy import deepcopy
from itertools import product
from math import comb, prod

import pytest

from tools.data_audit import gate_benchmark_counts as counts, gate_profile, gate_witness

_ERROR = '^GATE_BENCHMARK_COUNTS_MISMATCH$'


@pytest.fixture
def facts():
    return gate_profile._read_pinned('2026-12-21-benchmark-summary.json',
        '20802010d29ecf567baa4b890d640d2b74964ebd1a4444e0a8be67698f2e0f28')


def test_actual_joint_cells_versus_pooled_and_marginal_counts(facts):
    initial = deepcopy(facts)
    expected = dict(daily_pairs=[1, 6, 16, 15, 5], matched_daily_pairs=43, unique_pairs=39,
                    observed_labels=27, observed_categories=8, label_day_entries=31,
                    category_day_entries=17, matched_groups=16, rows=2099976, attempted=11979)
    assert counts.compare_counts(facts) == expected
    assert facts == initial
    for day in facts['daily']:
        day['label_category'].reverse()
    assert counts.compare_counts(facts) == expected


def _coarser(facts):
    margins, groups = [], Counter()
    for day in facts['daily']:
        left, right = Counter(), Counter()
        for item in day['label_category']:
            label, code, n = item['label'], item['category'], item['rows']
            left[label] += n
            right[code] += n
            groups['BENIGN_WITH_ATTEMPTED' if label == 'BENIGN' or code != '-1' else label] += n
        margins.append((left, right))
    return margins, groups


def test_two_by_two_change_preserves_both_daily_margins_and_sixteen_groups(facts):
    before = _coarser(facts)
    assert before[1] == gate_witness.read_fields()['classes']
    day = facts['daily'][2]
    pairs = {(row['label'], row['category']): row for row in day['label_category']}
    changes = [('DoS Hulk - Attempted', '0', 579, 580),
               ('DoS Hulk - Attempted', '4', 2, 1),
               ('DoS Slowhttptest - Attempted', '0', 563, 562),
               ('DoS Slowhttptest - Attempted', '4', 1, 2)]
    for word, code, old, new in changes:
        assert pairs[word, code]['rows'] == old
        pairs[word, code]['rows'] = new
    assert len(pairs) == 16 and _coarser(facts) == before
    with pytest.raises(ValueError, match=_ERROR):
        counts.compare_counts(facts)


def test_count_tables_with_known_support_but_hidden_cell_frequencies(facts):
    # Use only positive cell keys, author margins and the pooled comparison.
    # Every row has either only -1 or only attempt categories, so the 16
    # projected groups impose no extra constraints on cell allocations.
    author = gate_profile.read_evidence()[3]
    published = gate_witness.read_fields()['classes']
    pooled, observed = Counter(), Counter()
    choices = []
    for day, note in zip(facts['daily'], author['files'], strict=True):
        support = {(e['label'], e['category']) for e in day['label_category']}
        assert len(support) == len(day['label_category'])
        observed.update(support)
        left, right = Counter(note['labels']), Counter(note['attempted_categories'])
        assert set(left) == {s for s, _ in support} and set(right) == {k for _, k in support}
        for label, n in left.items():
            codes = {k for s, k in support if s == label}
            assert '-1' not in codes or codes == {'-1'}
            pooled['BENIGN_WITH_ATTEMPTED' if label == 'BENIGN' or '-1' not in codes else label] += n
        # A margin with one remaining cell fixes it uniquely. Subtract
        # that positive count from both margins until no such cell remains.
        while support:
            row = Counter(s for s, _ in support)
            col = Counter(k for _, k in support)
            single = next(((s, k) for s, k in sorted(support) if row[s] == 1 or col[k] == 1), None)
            if single is None:
                break
            s, k = single
            fixed = left[s] if row[s] == 1 else right[k]
            assert 0 < fixed <= min(left[s], right[k])
            left[s] -= fixed
            right[k] -= fixed
            support.remove(single)
        left, right = +left, +right
        assert left.total() == right.total() and support == set(product(left, right))
        if not support:
            assert not left and not right
            choices.append(1)
            continue
        # The remaining rectangle has two columns. Choosing the smaller
        # one fixes the other. Each retained cell must remain positive.
        assert len(right) == 2
        small = min(right.values())
        ranges = (range(1, min(small + 1, count)) for count in left.values())
        choices.append(sum(sum(parts) == small for parts in product(*ranges)))
        if note['day'] == 'wednesday':
            assert sorted(left.values()) == [564, 581, 1706] and right == {'0': 2847, '4': 4}
        else:
            assert note['day'] == 'thursday' and sorted(left.values()) == [5, 45, 655, 1221]
            assert right == {'0': 1908, '2': 18}
    assert pooled == published and len(pooled) == 16
    assert {k: n for k, n in observed.items() if n > 1} == {('BENIGN', '-1'): 5}
    assert choices == [1, 1, comb(3, 2), comb(17, 3) - comb(13, 3), 1]
    assert prod(choices) == 1182


def test_pooled_joint_cells_cannot_replace_the_day_check(facts):
    # Exchange two same-key counts without changing any pooled cell.
    days = facts['daily']
    for day, delta in zip(days[:2], (-1, 1), strict=True):
        assert day['label_category'][0]['label'] == 'BENIGN'
        day['label_category'][0]['rows'] += delta
        day['records'] += delta
    assert _coarser(facts)[1] == gate_witness.read_fields()['classes']
    with pytest.raises(ValueError, match=_ERROR):
        counts.compare_counts(facts)


@pytest.mark.parametrize('change', [
    'missing', 'duplicate', 'shift', 'split', 'float', 'bool', 'negative', 'zero', 'wrong-code',
    'extra-key', 'empty', 'file', 'order', 'tuple', 'records', 'unobserved', 'absent-cell',
])
def test_missing_or_ambiguous_joint_cells_fail_closed(facts, change):
    day = facts['daily'][2]
    cells = day['label_category']
    entry = next(cell for cell in cells if cell['rows'] == 1)
    if change == 'missing':
        facts['daily'].pop()
    elif change == 'duplicate':
        facts['daily'][1] = facts['daily'][2]
    elif change == 'shift':
        cells[0]['rows'] -= 1
        cells[1]['rows'] += 1
    elif change == 'split':
        cells[0]['rows'] -= 1
        cells.append(dict(cells[0], rows=1))
    elif change in ('float', 'bool', 'negative', 'zero'):
        entry['rows'] = {'float': 1.0, 'bool': True, 'negative': -1, 'zero': 0}[change]
    elif change == 'wrong-code':
        entry['category'] = int(entry['category'])
    elif change == 'extra-key':
        entry['attempted_category'] = entry['category']
    elif change == 'empty':
        day['label_category'] = []
    elif change == 'file':
        day['file'] = day['file'].upper()
    elif change == 'order':
        facts['daily'].reverse()
    elif change == 'tuple':
        day['label_category'] = tuple(cells)
    elif change == 'records':
        day['records'] *= 1.0
    elif change == 'unobserved':
        entry['label'] = 'Heartbleed - Attempted'
    else:
        del entry['label']
    with pytest.raises(ValueError, match=_ERROR) as failure:
        counts.compare_counts(facts)
    assert failure.value.__suppress_context__


@pytest.mark.parametrize('source', ['old_day', 'new_day', 'old_full', 'new_full', 'author', 'group'])
def test_each_earlier_record_is_bound_separately(facts, monkeypatch, source):
    profile, evidence = gate_profile.report_and_evidence()
    old, _, audit, author = evidence
    monkeypatch.setattr(gate_profile, 'report_and_evidence', lambda: (profile, evidence))
    if source == 'author':
        author['files'][0]['labels']['BENIGN'] -= 1
    elif source == 'group':
        fields = gate_witness.read_fields()
        fields['classes']['BENIGN_WITH_ATTEMPTED'] -= 1
        monkeypatch.setattr(gate_witness, 'read_fields', lambda: fields)
    else:
        report = old['minute_audit'] if source.startswith('old') else audit['actual_result']
        if source.endswith('day'):
            report = report['files'][0]
        report['label_category_counts'][0]['rows'] -= 1
    with pytest.raises(ValueError, match=_ERROR):
        counts.compare_counts(facts)
