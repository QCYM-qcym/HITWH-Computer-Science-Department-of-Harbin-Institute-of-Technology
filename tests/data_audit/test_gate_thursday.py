"""Independent window checks for the pinned public Thursday summaries."""
from copy import deepcopy
from datetime import datetime
from pathlib import Path

import pytest

from tools.data_audit import gate_alignment, gate_cross, gate_profile, gate_rules, gate_shift
from tools.data_audit.gate_thursday import bounds


@pytest.fixture(scope='module')
def reference():
    i1, _, audit, _ = gate_profile.read_evidence()
    g = audit['actual_result']
    spans = gate_shift.completion_ranges(
        gate_rules.read_fields(), g, i1['time_only_label_blind_profile']['files'][3],
        3, datetime(2017, 7, 6, 12, 32))
    return spans, gate_alignment.load_report(), g, gate_cross.load_report()


def test_two_extra_full_windows_not_eleven(reference, monkeypatch):
    def no_reads(*args, **kwargs):
        raise AssertionError('bounds must only use the supplied aggregates')

    monkeypatch.setattr(Path, 'open', no_reads)
    counts = bounds(*reference)['observed']
    assert counts == dict(added=11, added_full=2, prior_explicit_min=9,
                          code0=5, without_code0=6, code0_prior_explicit_min=3,
                          without_code0_prior_explicit_min=4)
    # Any allocation of the at most two clean T endpoints obeys both floors.
    for clean in range(3):
        for occupied in range(clean + 1):
            assert 5 - occupied >= 3 and 6 - (clean - occupied) >= 4


def test_closed_rule_envelopes_do_not_reach_any_window(reference):
    spans, alignment, *_ = reference
    report = bounds(*reference)['conditional']
    assert report['clean'] == [134, 147, 249]
    assert (report['left_end'], report['right_start']) == (73, 259)
    possible = {k for a, b in spans for x, y in alignment['shift_us']['intervals']
                for k in range((a + x) // 60000000, (b + y) // 60000000 + 1)}
    assert all(not possible.intersection(range(t-30, t+1)) for t in report['clean'])


def test_last_microsecond_before_earliest_window_is_outside(reference):
    spans, alignment, g, joint = deepcopy(reference)
    spans[0] = (spans[0][0], 104 * 60000000 - alignment['shift_us']['intervals'][-1][1] - 1)
    assert bounds(spans, alignment, g, joint)['conditional']['left_end'] == 103


@pytest.mark.parametrize('defect', ['left', 'right', 'missing', 'boolean', 'day', 'order',
                                    'occupancy', 'unknown', 'high', 'shift', 'protocol', 'segment'])
def test_malformed_or_unsupported_evidence_rejected(reference, defect):
    spans, alignment, g, joint = deepcopy(reference)
    if defect == 'left':
        spans[0] = (spans[0][0], 104 * 60000000 - alignment['shift_us']['intervals'][-1][1])
    elif defect == 'right':
        spans[-1] = (249 * 60000000 - alignment['shift_us']['intervals'][0][0], spans[-1][1])
    elif defect == 'missing':
        spans.pop()
    elif defect == 'boolean':
        joint['days'][2]['common_occupied'][0][2] = True
    elif defect == 'day':
        joint['days'][2]['day'] = '2017-07-07'
    elif defect == 'order':
        joint['class_order'].reverse()
    elif defect == 'occupancy':
        joint['days'][2]['common_occupied'][0][2] = 12
    elif defect == 'unknown':
        g['policies']['P_B']['segments'][5]['common_label_counts']['unknown'] = 1
    elif defect == 'high':
        g['policies']['P_A']['high_completion']['high_intervals'] = []
    elif defect == 'protocol':
        g['unresolved_source_protocol'] = False
    elif defect == 'segment':
        g['unresolved']['segments'][5]['occupied_intervals'].pop()
    else:
        alignment['shift_us']['intervals'][1][1] = True
    with pytest.raises(ValueError, match='^GATE_THURSDAY_MISMATCH$'):
        bounds(spans, alignment, g, joint)
