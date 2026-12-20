"""Protocol-0 occupancy from published aggregates and invented clock runs only."""
from copy import deepcopy
from datetime import datetime, timedelta

import pytest

from tools.data_audit import gate_profile, gate_supply


@pytest.fixture(scope='module')
def evidence():
    doc = gate_profile.read_evidence()[2]
    return doc, gate_supply._summarize(doc)


def test_raw_occupied_eligible_records_and_valid_inputs_are_separate(evidence):
    from tools.data_audit import gate_occupancy

    out = gate_occupancy.summarize(*evidence)
    assert out['all_source'] == dict(calendar=2452, occupied=1337, registered=2439,
        eligible_occupied=1328, outside_occupied=7, invalid_occupied=9)
    assert out['total']['raw_occupied'] == 1330
    assert out['total']['eligible_occupied'] == 1328
    assert out['total']['current'] == dict(total=2429, occupied=1321)
    assert out['test']['current'] == dict(total=1953, occupied=1058)
    assert [s['current']['occupied'] for s in out['segments']] == [102, 66, 95, 268, 281, 251, 258]
    assert [s['h30']['occupied'] for s in out['segments']] == [80, 50, 79, 249, 264, 234, 240]
    for scope, expected in [
        ('total', [(2322, 1253, 6, 13), (2217, 1196, 6, 12), (2217, 1196, 14, 22)]),
        ('test', [(1891, 1019, 6, 11), (1831, 987, 6, 11), (1831, 987, 14, 19)]),
    ]:
        for key, (n, occupied, lo, hi) in zip(('h15', 'h15_common', 'h30'), expected, strict=True):
            assert out[scope][key] == dict(total=n, occupied=occupied, past_min=lo, past_max=hi, past_any=n)


def test_high_normal_and_unresolved_current_are_not_the_same_as_exposed_history(evidence):
    from tools.data_audit import gate_occupancy

    groups = gate_occupancy.summarize(*evidence)['policies']
    assert groups['P_U'] == groups['P_A']
    for policy, n, current, high, counts in [('P_U', 1128, 620, 27, [7, 8, 2, 1]),
                                             ('P_B', 1421, 777, 33, [7, 8, 2, 3])]:
        g = groups[policy]
        assert (g['normal'], g['normal_occupied']) == (n, current)
        assert (g['high'], g['high_occupied']) == (high, sum(counts))
        assert (g['ordinary'], g['ordinary_occupied']) == (n - high, current - sum(counts))
        assert [d['high_occupied'] for d in g['days']] == counts
        for key in ('high_clear_with_past15', 'high_clear_with_past30'):
            assert g[key] == sum(row[key] for row in g['days']) == high - sum(counts)


def test_histories_exclude_now_and_restart_at_gaps_and_adjacent_boundaries():
    from tools.data_audit import gate_occupancy

    minute = timedelta(minutes=1)
    axis = [datetime(2026, 1, 1) + i * minute for i in range(101)]
    # First run ends before the gap at 34. The second segment starts at
    # minute 68 immediately after the first, with no missing timestamp.
    sections = [axis[:34] + axis[35:68], axis[68:]]
    occupied = {axis[i] for i in (0, 15, 30, 34, 35, 51, 66, 67, 83, 99)}
    for section in sections:
        runs = gate_supply.payload._clock_intervals(section)
        for width in (15, 30):
            expected = {}
            for endpoint in section:
                prior = {endpoint - j * minute for j in range(1, width + 1)}
                if prior.issubset(section):
                    expected[endpoint] = len(prior & occupied)
            assert gate_occupancy._past(runs, occupied, width) == expected
    # No contemporaneous hit at 30 may influence its own history.
    runs = gate_supply.payload._clock_intervals(axis[:34])
    assert gate_occupancy._past(runs, {axis[30]}, 30) == dict(zip(axis[30:34], (0, 1, 1, 1), strict=True))


@pytest.mark.parametrize('change', [
    'identity', 'wrong_protocol', 'bool_histogram', 'eligible_records', 'raw_interval',
    'eligible_occupied', 'segment_swap', 'validity_mismatch', 'outside', 'high_reassignment',
    'day_count', 'false_approval', 'unknown_input', 'aggregate_hist', 'invalid_reason',
    'window_size', 'normal_overlap',
])
def test_inconsistent_public_projection_is_rejected_without_echoing_fields(evidence, change):
    from tools.data_audit import gate_occupancy

    doc, supply = deepcopy(evidence)
    source = doc['actual_result']
    segs = source['unresolved']['segments']
    if change == 'identity':
        supply['source_sha256'] = '0' * 64
    elif change == 'wrong_protocol':
        source['unresolved_source_protocol'] = False
    elif change == 'bool_histogram':
        segs[0]['count_histogram']['3'] = True
    elif change == 'eligible_records':
        source['record_channels']['segments'][0]['eligible_protocol_channels']['unresolved'] -= 1
    elif change == 'raw_interval':
        # Preserve lengths and counts, but move a raw hit beyond this day's valid clock.
        runs = segs[0]['occupied_intervals']
        runs[0] = {**runs[0], 'start': '2017-06-03 00:00:00.000000',
                   'end': '2017-06-03 00:%02d:00.000000' % runs[0]['minutes']}
    elif change == 'eligible_occupied':
        segs[1]['eligible_occupied_minutes'] += 1
    elif change == 'segment_swap':
        segs[0], segs[1] = segs[1], segs[0]
    elif change == 'validity_mismatch':
        source['policies']['P_A']['segments'][3]['valid_intervals'].pop(0)  # H30 unchanged
    elif change == 'outside':
        source['unresolved']['all_source']['excluded_reasons']['outside_candidate_ranges'] -= 1
    elif change == 'high_reassignment':
        detail = source['policies']['P_U']['high_completion']['unresolved_overlap']
        detail['test_high_normal_with_unresolved'] -= 1
        detail['test_ordinary_normal_with_unresolved'] += 1
    elif change == 'day_count':
        supply['policies']['P_U']['days'][0]['h15'] -= 1
    elif change == 'false_approval':
        supply['gate'] = 'PASS'
    elif change == 'aggregate_hist':
        # Totals, eligible hits and weighted record counts survive. Out-of-
        # scope minutes cannot contribute hits to an eligible distribution.
        hist = source['unresolved']['all_source']['eligible_count_histogram']
        hist['1'] -= 1
        hist['2'] += 2
        hist['3'] -= 1
    elif change == 'invalid_reason':
        segs[1]['excluded_reasons'] = {'outside_candidate_ranges': 1}
    elif change == 'window_size':
        source['candidate']['history_minutes'] = [1, 2]
    elif change == 'normal_overlap':
        detail = source['policies']['P_U']['high_completion']['unresolved_overlap']
        detail['test_common_current_normal_with_unresolved'] -= 1
        detail['test_ordinary_normal_with_unresolved'] -= 1
    else:
        doc = {'actual_result': 'private/source'}
    with pytest.raises(ValueError, match='^GATE_OCCUPANCY_MISMATCH$') as exc:
        gate_occupancy.summarize(doc, supply)
    assert exc.value.__suppress_context__
