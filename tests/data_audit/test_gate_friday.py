"""Local minute examples test necessary bounds, never claim source labels."""
from datetime import datetime

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
import pytest

from tools.data_audit import gate_alignment, gate_friday, gate_profile, gate_rules, gate_shift


@pytest.fixture
def evidence():
    old, _, audit, _ = gate_profile.read_evidence()
    alignment = gate_alignment.load_report()
    origin = datetime.fromisoformat(alignment['history']['friday_origin'])
    ranges = gate_shift.completion_ranges(gate_rules.read_fields(), audit['actual_result'],
                                        old['time_only_label_blind_profile']['files'][4], 4, origin,
                                        attacks_only=True)
    return ranges, alignment


def test_eight_endpoints_independent_of_call_order(evidence):
    spans, alignment = evidence
    result = gate_friday.bounds(spans, alignment)
    assert result == gate_friday.bounds(spans[::-1], alignment)
    assert result['first_latest'] == [83, 92]
    assert result['second_latest'] == [279, 289]
    assert result['clean'] == [14, 146, 242, 243, 244]
    assert result['earlier'] == [112]
    assert result['near'] == [293]
    assert result['h15_uncertain'] == [105]
    assert (result['next_three_cap'], result['last_two_cap'], result['minimum_gap']) == (174, 118, 171)
    threshold = result['h15_possible_from_us']
    assert threshold == -122_903_729
    assert [(min(spans)[1] + d) // 60_000_000 for d in (threshold-1, threshold)] == [89, 90]


@pytest.mark.parametrize('change', ['missing', 'duplicate', 'boolean', 'wrong_unit', 'prefix', 'shift', 'status'])
def test_reject_bad_premises(evidence, change):
    spans, alignment = evidence
    if change == 'missing':
        spans.pop()
    elif change == 'duplicate':
        spans[0] = spans[1]
    elif change == 'boolean':
        spans[0] = (True, spans[0][1])
    elif change == 'wrong_unit':
        spans[:] = [(a // 1000, b // 1000) for a, b in spans]
    elif change == 'prefix':
        alignment['history']['friday_first_non_normal'] -= 1
    elif change == 'shift':
        alignment['shift_us']['intervals'][0][1] += 1
    else:
        alignment['actual_shift_us'] = 0
    with pytest.raises(ValueError, match='^GATE_FRIDAY_MISMATCH$'):
        gate_friday.bounds(spans, alignment)


def _example(blocks):
    # Illustrate only B high positions, prefix and B current/H15/H30 totals.
    # Four runs spanning 136 buckets, with 29 interior one-minute holes.
    present = np.zeros(450, dtype=bool)
    for left, right in blocks:
        present[left:right+1] = True
    holes = [i for left, right in blocks for i in range(left+1, right, 2)]
    present[holes[:29]] = False
    windows = sliding_window_view(np.pad(present, (30, 0)), 31)
    assert [windows[:, -w:].any(axis=1).sum() for w in (1, 16, 31)] == [107, 196, 256]
    assert np.flatnonzero(present)[0] == 32
    high = windows[[14, 105, 112, 146, 242, 243, 244, 293]]
    assert not high[:, -1].any()
    return np.where(high[:, -16:].any(axis=1), 'near',
                    np.where(high.any(axis=1), 'earlier', 'clean')).tolist()


def test_without_rule_times_the_same_b_counts_allow_all_three_cases():
    for group, blocks in [
        ('clean', [(32, 74), (147, 181), (300, 327), (362, 391)]),
        ('earlier', [(32, 84), (115, 126), (172, 222), (253, 272)]),
        ('near', [(32, 104), (135, 145), (209, 241), (274, 292)]),
    ]:
        assert _example(blocks) == ['clean'] + [group] * 7


def test_even_at_zero_shift_two_local_examples_disagree_at_105(evidence):
    spans, _ = evidence
    for group, last in [('earlier', 89), ('near', 90)]:
        blocks = [(32, last), (263, 288), (319, 353), (384, 489-last)]
        for (start, end), (left, right) in zip(sorted(spans), blocks, strict=True):
            assert start // 60_000_000 <= left <= right <= end // 60_000_000
        assert _example(blocks) == ['clean', group, 'earlier', 'clean', 'clean', 'clean', 'clean', 'near']
