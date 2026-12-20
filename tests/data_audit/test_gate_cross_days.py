"""Cross-version arithmetic from the registered public aggregates only."""
import pytest

from tools.data_audit import gate_cross_days, gate_profile


def evidence():
    old, cfg, audit, _ = gate_profile.read_evidence()
    return old, cfg, audit['actual_result']


def test_four_way_counts_and_warmup_order():
    rows = gate_cross_days.days(*evidence())
    assert [r['day'] for r in rows] == [f'2017-07-0{i}' for i in range(4, 8)]
    expected = {
        'all': [(358,118,1,8), (419,32,6,48), (353,54,13,62), (98,67,276,40)],
        'overlap': [(198,65,1,4), (240,14,4,23), (188,23,5,35), (53,35,148,22)],
        'common': [(335,113,0,6), (389,32,6,48), (337,54,11,50), (67,67,276,40)],
        'first': [(15,0,0,0), (15,0,0,0), (14,0,1,0), (15,0,0,0)],
        'second': [(7,5,1,2), (15,0,0,0), (2,0,1,12), (15,0,0,0)],
        'isolated': [(1,0,0,0), (0,0,0,0), (0,0,0,0), (1,0,0,0)],
    }
    for key, counts in expected.items():
        assert [r[key] for r in rows] == [dict(zip('NATX', v, strict=True)) for v in counts]
    flags = ('0111111101010110101010101010101', '110111010101010100101010111010',
             '111101010101010101010101010101', '1101011101010101010101010110101')
    for row, mask in zip(rows, flags, strict=True):
        assert set(row) == set(expected) | {'day', 'flags'}
        assert row['flags'] == tuple(i == '1' for i in mask)
        assert all(type(x) is bool for x in row['flags'])


@pytest.mark.parametrize('case', ['prior_axis', 'prior_invalid', 'source', 'clock', 'unknown',
                                  'bad_order', 'underflow', 'boolean', 'history', 'isolated'])
def test_corrupt_marginals_or_identity_rejected(case):
    old, cfg, result = evidence()
    prior = old['minute_audit']['conditional']
    prev = prior['P_U']['segments'][3]
    now = result['policies']
    u, b, a = (now[p]['segments'][3] for p in ('P_U', 'P_B', 'P_A'))
    if case == 'prior_axis':
        prev['valid_intervals'].pop()
    elif case == 'prior_invalid':
        prev['invalid_minutes'] -= 1
    elif case == 'source':
        prev['raw_completed_records'] -= 1
    elif case == 'clock':
        cfg['preserved_rules']['minute_seconds'] = 30
    elif case == 'unknown':
        b['unknown'] += 1
        b['normal'] -= 1
    elif case == 'bad_order':
        a['normal'] += 1
        a['attack'] -= 1
    elif case == 'underflow':
        b['history']['15']['current_label_counts'].update(normal=345, attack=124)
    elif case == 'boolean':
        b['unknown'] = True
    elif case == 'history':
        u['common_label_counts']['unknown'] += 1
    elif case == 'isolated':
        u['normal'] -= 1
        u['attack'] += 1
        b['normal'] -= 1
        b['attack'] += 1
        a['normal'] -= 1
        a['attack'] += 1
    with pytest.raises(ValueError, match='^GATE_CROSS_DAYS_MISMATCH$'):
        gate_cross_days.days(old, cfg, result)


@pytest.mark.parametrize('case', ['sources', 'authority', 'policy', 'occupancy', 'unknown',
                                  'underflow', 'prior_attempted', 'common', 'boundary'])
def test_cross_evidence_rejected(case):
    old, cfg, result = evidence()
    u = old['minute_audit']['conditional']['P_U']['segments'][3]
    if case == 'sources':
        cfg['expected_inputs'][1]['sha256'] = '0' * 64
    elif case == 'authority':
        old['minute_audit']['source_sha_binding'] = 'UNVERIFIED'
    elif case == 'policy':
        cfg['labels']['policy']['attempted'] = 'normal'
    elif case == 'occupancy':
        result['unresolved']['segments'][3]['occupied_intervals'].pop()
    elif case == 'unknown':
        u['attack_present_unknown'] -= 1
    elif case == 'underflow':
        b = old['minute_audit']['conditional']['P_B']['segments'][3]
        u.update(normal=158, unknown=275)
        a = old['minute_audit']['conditional']['P_A']['segments'][3]
        a.update(normal=158, attack=59, attack_present_unknown=68)
        assert b['normal'] - u['normal'] == 2  # T would exceed the new total of one.
    elif case == 'prior_attempted':
        result['policies']['P_A']['segments'][3]['attempted'] -= 1
    elif case == 'common':
        result['policies']['P_U']['segments'][3]['common_attack_present'] -= 1
    elif case == 'boundary':
        old['time_only_label_blind_profile']['candidate_registration']['history_minutes'] = [30]
    with pytest.raises(ValueError, match='^GATE_CROSS_DAYS_MISMATCH$'):
        gate_cross_days.days(old, cfg, result)
