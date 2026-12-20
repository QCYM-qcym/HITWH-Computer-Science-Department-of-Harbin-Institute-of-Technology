"""Only committed aggregate fields, never the external project's code or payload."""
from copy import deepcopy

import pytest

from tools.data_audit import gate_profile, gate_witness_counts as witness

_ERROR = '^GATE_WITNESS_COUNTS_MISMATCH$'


@pytest.fixture(scope='module')
def pinned():
    fields = gate_profile._read_pinned('2026-12-21-external-manifest.json',
        '877518329df2917b0036af8df2f48341dbd85c4a4b9263622982d50557b7eda8')
    return fields, *gate_profile.report_and_evidence()


def test_only_the_published_precleaning_projection_is_compared(pinned):
    snapshot = deepcopy(pinned)
    result = witness.compare(*pinned)
    assert snapshot == pinned
    days = [('monday', 371624, 0, 3), ('tuesday', 322078, 39, 0), ('wednesday', 496641, 5876, 1),
            ('thursday', 362076, 1997, 1), ('friday', 547557, 4067, 0)]
    assert result == dict(matched_groups=16, rows=2099976, attempted=11979, nonfinite_cells=10,
                          affected_rows=5, original_benign=1582566, grouped_benign=1594545,
                          observed_labels=27, daily=[dict(day=day, rows=n, attempted=t, affected_rows=k,
                                                         nonfinite_cells=k*2) for day, n, t, k in days])
    assert pinned[2][2]['actual_result']['final_label_policy'] == 'NOT_APPROVED'


@pytest.mark.parametrize('field', ['rows', 'attempted_to_benign', 'nonfinite_cells', 'classes'])
@pytest.mark.parametrize('version', ['missing', 'bool', 'float'])
def test_strict_external_counts(pinned, field, version):
    fields, profile, evidence = deepcopy(pinned)
    if field == 'classes':
        target, field = fields['classes'], 'Heartbleed'
    else:
        target = fields
    if version == 'missing':
        target.pop(field)
    else:
        target[field] = True if version == 'bool' else float(target[field])
    with pytest.raises(ValueError, match=_ERROR):
        witness.compare(fields, profile, evidence)


@pytest.mark.parametrize('change', ['swap', 'alias', 'extra', 'collapsed', 'attempted'])
def test_total_preserving_external_drift(pinned, change):
    fields, profile, evidence = deepcopy(pinned)
    classes = fields['classes']
    if change == 'swap':
        classes['DDoS'], classes['Portscan'] = classes['Portscan'], classes['DDoS']
    elif change == 'alias':
        classes['BENIGN'] = classes.pop('BENIGN_WITH_ATTEMPTED')
    elif change == 'extra':
        classes['Heartbleed - Attempted'] = 0
    elif change == 'collapsed':
        classes['BENIGN_WITH_ATTEMPTED'] -= 1
        classes['Portscan'] += 1
    else:
        fields['attempted_to_benign'] += 1
    assert sum(classes.values()) == fields['rows']
    with pytest.raises(ValueError, match=_ERROR):
        witness.compare(fields, profile, evidence)


@pytest.mark.parametrize('change', ['old_pair', 'new_pair', 'profile', 'notebook', 'day_swap',
                                    'field', 'bool_one', 'bool_zero', 'bool_pair', 'float_author', 'per_day'])
def test_historical_pairs_days_and_cell_units_are_bound(pinned, change):
    fields, profile, evidence = deepcopy(pinned)
    old, _, audit, author = evidence
    current = audit['actual_result']
    files = old['release_record_profile']['files']
    if change in ('old_pair', 'new_pair'):
        source = old['minute_audit'] if change == 'old_pair' else current
        counts = source['files'][2]['label_category_counts']
        counts[0]['rows'], counts[-1]['rows'] = counts[-1]['rows'], counts[0]['rows']
    elif change == 'profile':
        profile['row_classes']['attempted'] += 1
    elif change == 'notebook':
        labels = author['files'][2]['labels']
        labels['DoS Hulk'] -= 1
        labels['BENIGN'] += 1
    elif change == 'day_swap':
        author['files'][3:5] = author['files'][3:5][::-1]
    elif change == 'field':
        issue = files[2]['fields']
        issue['Flow Packets/s']['nonfinite'] -= 1
        issue['Flow Bytes/s']['nonfinite'] += 1
    elif change == 'bool_one':
        files[2]['source_field_issue_rows'] = True
    elif change == 'bool_zero':
        files[1]['fields']['Flow Bytes/s']['nonfinite'] = False
    elif change == 'bool_pair':
        pairs = current['files'][2]['label_category_counts']
        next(pair for pair in pairs if pair['rows'] == 1)['rows'] = True
    elif change == 'float_author':
        author['files'][2]['rows'] = float(author['files'][2]['rows'])
    else:
        files[2]['source_field_issue_rows'] -= 1
        files[3]['source_field_issue_rows'] += 1
    with pytest.raises(ValueError, match=_ERROR):
        witness.compare(fields, profile, evidence)


def test_joint_reallocation_despite_identical_label_and_category_totals(pinned):
    fields, profile, evidence = deepcopy(pinned)
    result = evidence[2]['actual_result']
    # Preserve both marginals and the agreement of daily vs overall totals.
    # The earlier audit recorded the same 2x2 subtable.
    for source in (result, result['files'][2]):
        for row in source['label_category_counts']:
            if row['label'] in ('DoS Hulk - Attempted', 'DoS Slowhttptest - Attempted'):
                if row['attempted_category'] in ('0', '4'):
                    delta = 1 if row['label'] == 'DoS Hulk - Attempted' else -1
                    row['rows'] += delta if row['attempted_category'] == '0' else -delta
    old, cfg, audit, author = evidence
    assert gate_profile._author(old, audit, author) == profile['source_evidence']
    assert gate_profile._vocabulary(cfg, result)[1] == profile['row_classes']
    with pytest.raises(ValueError, match=_ERROR):
        witness.compare(fields, profile, evidence)
