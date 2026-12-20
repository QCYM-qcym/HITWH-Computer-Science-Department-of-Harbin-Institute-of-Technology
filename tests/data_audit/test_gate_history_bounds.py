"""Independent prefix enumeration and mutations of published counts only."""
from copy import deepcopy
from itertools import combinations, product

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
import pytest

from tools.data_audit import gate_profile


@pytest.fixture(scope='module')
def audit():
    return gate_profile.read_evidence()[2]


def test_bounds_keep_the_current_normal_population_intact(audit):
    from tools.data_audit import gate_history_bounds as bounds

    table = bounds.summarize(audit)
    assert table['P_A'] == table['P_U']
    cases = {
        'P_U': [(335, 245, [45, 45], [45, 45], [6, 6]),
                (389, 303, [56, 56], [30, 30], [15, 15]),
                (337, 212, [95, 96], [29, 30], [0, 1]),
                (67, 32, [35, 35], [0, 0], [15, 15])],
        'P_B': [(335, 245, [45, 45], [45, 45], [8, 8]),
                (395, 303, [62, 62], [30, 30], [15, 15]),
                (348, 214, [98, 101], [33, 36], [0, 3]),
                (343, 194, [89, 89], [60, 60], [15, 15])],
    }
    for policy, expected in cases.items():
        for i, (row, (c, d, near, far, short)) in enumerate(zip(table[policy], expected, strict=True), 4):
            assert row == dict(day=f'2017-07-{i:02}', current=c, full=d, affected=c-d, near=near,
                               far_only=far, short_only=short)
            assert near[0] + far[1] == near[1] + far[0] == row['affected']


def test_two_block_prefix_pairs_match_exhaustive_nested_sequences():
    from tools.data_audit import gate_history_bounds as bounds

    # For Thursday, enumerate the 16-point windows over two 15-point
    # blocks. U is missing one of B's first 15 and one of B's next three.
    possible = set()
    for second in combinations(range(15, 30), 3):
        b = np.ones(30, dtype=bool)
        b[15:] = False
        b[list(second)] = True
        indices = list(product(range(15), second))
        u = np.tile(b, (len(indices), 1))
        u[np.arange(len(indices))[:, None], np.asarray(indices)] = False
        count_b = int(sliding_window_view(b, 16).all(axis=-1).sum())
        counts_u = sliding_window_view(u, 16, axis=1).all(axis=-1).sum(axis=1)
        possible.update((int(k), count_b) for k in np.unique(counts_u))
    assert possible == {(0, 0), (0, 1), (0, 2), (0, 3), (1, 2), (1, 3)}
    assert {(u, b) for u, b, _ in bounds._prefix_pairs(14, 15, 2, 3)} == possible


def test_joint_projection_does_not_combine_incompatible_daily_extremes(audit):
    from tools.data_audit import gate_history_bounds as bounds

    rows, pairs = bounds._with_pairs(audit)
    assert rows == bounds.summarize(audit)
    assert pairs == [{(6, 8)}, {(15, 15)}, {(0, 0), (0, 1), (0, 2), (0, 3), (1, 2), (1, 3)}, {(15, 15)}]


def test_run_budget_alone_does_not_pin_the_tuesday_prefix():
    from tools.data_audit import gate_history_bounds as bounds

    # N-B pays one for an isolated normal minute, then 15 for the
    # initial normal run. At most three other 16+-minute runs remain.
    assert bounds._run_floor(358, 296, 245, 1) == 6
    assert bounds._run_floor(359, 298, 245, 1) == 8
    pairs = {(u, b) for u, b, _ in bounds._prefix_pairs(15, 15, 7, 8) if u >= 6 and b >= 8}
    assert pairs == {(6, 8), (7, 8)}
    assert {(u, b) for u, b in pairs if 296-u == 298-b} == {(6, 8)}


@pytest.mark.parametrize('mutation', [
    'wrong_run_shape', 'not_same_run', 'non_nested', 'different_a', 'bad_capacity',
    'changed_test_rule', 'wrong_dates', 'bool', 'impossible_second_block', 'bad_shared_tail',
    'missing_day', 'h30_mismatch', 'wrong_window', 'approval', 'daily_normal', 'attempted',
    'unaccounted_attack', 'not_normal_candidate',
])
def test_history_argument_fails_closed_for_inconsistent_aggregates(audit, mutation):
    from tools.data_audit import gate_history_bounds as bounds

    doc = deepcopy(audit)
    source = doc['actual_result']
    u, b, a = [source['policies'][p]['segments'][3] for p in ('P_U', 'P_B', 'P_A')]
    if mutation == 'wrong_run_shape':
        for s in (u, b, a):
            runs = s['valid_intervals']
            runs[0]['minutes'] = 2
            runs[0]['start'] = '2017-07-04 11:53:00.000000'
            runs[1]['minutes'] -= 1
            runs[1]['start'] = '2017-07-04 11:57:00.000000'
    elif mutation == 'not_same_run':
        run = b['valid_intervals'][0]
        run.update(start='2017-07-04 11:53:00.000000', end='2017-07-04 11:54:00.000000')
    elif mutation == 'non_nested':
        b['history']['15']['normal_eligible'] = 295
    elif mutation == 'different_a':
        a['history']['15']['normal_eligible'] = 295
    elif mutation == 'bad_capacity':
        b['history']['15']['normal_eligible'] = 299
    elif mutation == 'changed_test_rule':
        b['normal_supply_rule'] = 'CURRENT_AND_HISTORY_ALL_NORMAL'
    elif mutation == 'wrong_dates':
        source['policies']['P_U']['days'][1]['day'] = '2026-01-01'
    elif mutation == 'bool':
        u['history']['15']['normal_eligible'] = True
    elif mutation == 'impossible_second_block':
        h = b['history']['15']['current_label_counts']
        h.update(normal=341, attack=128)
    elif mutation == 'bad_shared_tail':
        u['history']['15']['normal_eligible'] = a['history']['15']['normal_eligible'] = 289
    elif mutation == 'missing_day':
        source['policies']['P_U']['segments'].pop()
    elif mutation == 'h30_mismatch':
        u['history']['30']['normal_eligible'] += 1
    elif mutation == 'wrong_window':
        source['candidate']['history_minutes'] = [14, 30]
    elif mutation == 'daily_normal':
        day = source['policies']['P_U']['days'][1]
        day['normal'] += 1
        day['unknown'] -= 1
    elif mutation == 'attempted':
        u['attempted'] -= 1
    elif mutation == 'unaccounted_attack':
        u['attack_present_unknown'] -= 1
    elif mutation == 'not_normal_candidate':
        a['normal_supply_rule'] = ''
    else:
        doc['decision']['Data_Gate'] = 'PASS'
    with pytest.raises(ValueError, match='^GATE_HISTORY_BOUNDS_MISMATCH$') as error:
        bounds.summarize(doc)
    assert error.value.__suppress_context__
