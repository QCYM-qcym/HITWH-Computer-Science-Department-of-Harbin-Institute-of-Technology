"""Only public aggregate counts and in-memory counterexamples."""
from copy import deepcopy
import json

import pytest

from tools.data_audit import gate_cross_high, gate_profile


@pytest.fixture(scope='module')
def result():
    return gate_profile.read_evidence()[2]['actual_result']


def test_friday_added_normal_high_group_has_integer_row_bounds(result):
    original = deepcopy(result)
    report = gate_cross_high.summarize(result)
    assert result == original
    assert json.loads(json.dumps(report, allow_nan=False)) == {
        'p_a_mixed_attack_minutes': [127, 86, 129, 383],
        'friday': dict(threshold=1687.8, minimum_per_minute=1688, added_high=6,
                       added_occupied=2, attempted_minutes=316, attempted_rows=4067,
                       attempted_label='Botnet - Attempted', attempted_category='1',
                       rows_min=10128, attempted_max=3757, benign_min=6371),
    }


@pytest.mark.parametrize('case', [
    'mixed', 'float_mixed', 'attack_present', 'daily', 'attempted', 'attempted_category',
    'pair_duplicate', 'second_pair', 'missing_label', 'wrong_total', 'anomaly',
    'threshold', 'comparison', 'quantile', 'training', 'all_thresholds',
    'overlap', 'normal_total', 'high_total', 'day_high', 'false_subset', 'not_common',
    'noninteger', 'missing_ordinary', 'coverage', 'common_room', 'date', 'wrong_train',
    'float_rows', 'segment_count', 'false_overlap', 'threshold_implementation',
    'eligible_total', 'missing_channel', 'tainted_attack', 'missing_category', 'policy_status',
])
def test_invalid_cross_checks_do_not_echo_private_values(result, case):
    doc = deepcopy(result)
    u, b, a = (doc['policies'][k] for k in ('P_U', 'P_B', 'P_A'))
    friday = a['segments'][-1]
    high = b['high_completion']
    items = doc['files'][-1]['label_category_counts']
    if case == 'mixed':
        a['segments'][3]['mixed'] -= 1
    elif case == 'float_mixed':
        friday['mixed'] = float(friday['mixed'])
    elif case == 'attack_present':
        a['segments'][4]['attack_present'] -= 1
    elif case == 'daily':
        a['days'][3]['attack'] -= 1
    elif case == 'attempted':
        friday['attempted'] -= 1
    elif case == 'attempted_category':
        friday['source_attempted_categories']['1'] -= 1
    elif case == 'pair_duplicate':
        items.append(items[2])
    elif case == 'second_pair':
        items[2]['rows'] -= 1
        items.append(dict(label='Botnet - Attempted', attempted_category='2', rows=1))
    elif case == 'missing_label':
        del u['segments'][-1]['source_labels']['BENIGN']
    elif case == 'wrong_total':
        friday['raw_completed_records'] -= 1
    elif case == 'anomaly':
        doc['label_anomalies'] = {'private': 1}
    elif case == 'all_thresholds':
        for p in (u, b, a):
            p['high_completion']['threshold'] = 1688
    elif case in ('threshold', 'comparison', 'quantile'):
        high[case] = {'threshold': float('nan'), 'comparison': 'EQUAL', 'quantile': 0.99}[case]
    elif case == 'training':
        high['training_eligible'] -= 1
    elif case == 'overlap':
        high['unresolved_overlap']['test_high_normal_with_unresolved'] -= 1
    elif case == 'normal_total':
        high['test_normal'] += 1
    elif case == 'high_total':
        high['test_high_normal'] -= 1
    elif case == 'day_high':
        b['days'][-1]['test_high_normal'] -= 1
    elif case == 'noninteger':
        friday['source_labels']['BENIGN'] = float(friday['source_labels']['BENIGN'])
    elif case == 'missing_ordinary':
        high['unresolved_overlap']['test_ordinary_normal_with_unresolved'] -= 1
    elif case == 'coverage':
        doc['unresolved']['segments'][-1]['occupied_intervals'] = []
    elif case == 'common_room':
        b['segments'][-1]['common_label_counts']['normal'] = 67
        b['days'][-1]['test_common_current_normal'] = 67
        high['test_normal'] -= 276
        high['test_ordinary_normal'] -= 276
    elif case == 'date':
        b['days'][-1]['day'] = '2017-07-06'
    elif case == 'wrong_train':
        b['segments'][0]['common_normal'] = high['training_eligible'] = 149
    elif case == 'float_rows':
        doc['files'][-1]['rows'] = float(doc['files'][-1]['rows'])
    elif case == 'segment_count':
        b['segments'].pop(0)
    elif case == 'false_overlap':
        u['high_completion']['unresolved_overlap']['test_common_current_normal_with_unresolved'] += 1
    elif case == 'threshold_implementation':
        high['interpolation_implementation'] = 'UNVERIFIED'
    elif case == 'eligible_total':
        doc['files'][-1]['eligible_completed_records'] += 1
        for p in (u, b, a):
            p['segments'][-1]['eligible_completed_records'] += 1
    elif case == 'missing_channel':
        doc['record_channels']['segments'][-1]['raw_completed_records'] -= 1
    elif case == 'tainted_attack':
        a['segments'][4]['attack_present_unknown'] = 1
    elif case == 'missing_category':
        del doc['files'][-1]['source_attempted_categories']['1']
    elif case == 'policy_status':
        u['policy_status'] = 'APPROVED'
    else:
        # Keep the count and minute aligned while breaking membership.
        minute = 47 if case == 'false_subset' else 4
        high['high_intervals'][-6].update(start=f'2017-07-07 12:{minute:02}:00.000000',
                                          end=f'2017-07-07 12:{minute+1:02}:00.000000')
    with pytest.raises(ValueError, match='^GATE_CROSS_HIGH_MISMATCH$'):
        gate_cross_high.summarize(doc)
