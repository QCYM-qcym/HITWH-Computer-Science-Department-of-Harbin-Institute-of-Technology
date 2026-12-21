"""Published endpoint counts and toy histories, independent of rule clocks."""
from itertools import product
from pathlib import Path

import pytest

from tools.data_audit import gate_prefix, gate_profile, gate_supply


def test_derive_reads_only_pinned_g13u_summary(monkeypatch):
    opened = []
    original = Path.open

    def record(path, mode='r', *args, **kwargs):
        assert path == gate_supply._SOURCE and mode == 'rb'
        opened.append(path)
        return original(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', record)
    result = gate_prefix.derive()
    assert opened == [gate_supply._SOURCE]
    assert result['author_clock_assumed'] is False
    assert result['tuesday_origin'] == '2017-07-04T12:26:00'
    assert result['tuesday_first_non_normal'] == -9
    assert result['friday_origin'] == '2017-07-07T12:32:00'
    assert result['friday_first_non_normal'] == 32
    assert result['friday_last_non_normal_at_least'] == 434
    assert result['friday_endpoints'] == 450 and result['friday_p_b_full'] == 194
    assert result['friday_required_h30'] == 256
    assert result['friday_required_h15'] == 196
    assert result['friday_prefix_code0'] == 17
    assert result['friday_high_full'] == [14]
    assert result['friday_high_near'] == [112]
    assert result['friday_high_added'] == [105, 146, 242, 243, 244, 293]


def test_all_tiny_binary_runs_with_clean_warmup_and_no_far_only():
    # Window lengths 2 and 4 stand in for 15 and 30. At a given endpoint
    # the current label counts as an additional required normal.
    checked = 0
    for tail in product((False, True), repeat=9):
        seq = (True,)*4 + tail
        short, full = [[all(seq[i-w:i+1]) for i in range(4, len(seq))] for w in (2, 4)]
        if short != full or all(tail):
            continue
        first, last = gate_prefix._edges(len(tail), sum(full), sum(short), 2)
        assert first == tail.index(False)
        assert max(i for i, normal in enumerate(tail) if not normal) >= last
        checked += 1
    assert checked == 325


def test_clean_total_does_not_identify_prefix_after_a_far_only_endpoint():
    # A new five-long normal run after a break contributes a full endpoint.
    with pytest.raises(ValueError, match='^GATE_PREFIX_MISMATCH$'):
        gate_prefix._edges(6, 1, 3, 2)


@pytest.mark.parametrize('fault', ['split', 'isolated', 'history', 'friday', 'boolean',
                                  'occupancy', 'high', 'missing', 'code', 'segment', 'clock'])
def test_prefix_proof_rejects_detached_inputs(monkeypatch, fault):
    audit = gate_profile._read_pinned(gate_supply._SOURCE.name, gate_supply._DIGEST)
    g = audit['actual_result']
    u, b = g['policies']['P_U'], g['policies']['P_B']
    if fault == 'split':
        u['segments'][3]['valid_intervals'][-1]['minutes'] -= 1
    elif fault == 'isolated':
        u['segments'][3]['valid_intervals'][0]['minutes'] = True
    elif fault == 'history':
        u['segments'][3]['history']['15']['normal_eligible'] += 1
    elif fault == 'friday':
        b['segments'][6]['common_normal'] -= 1
    elif fault == 'boolean':
        u['segments'][6]['history']['30']['normal_eligible'] = True
    elif fault == 'occupancy':
        g['unresolved']['segments'][6]['occupied_intervals'].pop()
    elif fault == 'high':
        b['high_completion']['high_intervals'].pop()
    elif fault == 'code':
        g['unresolved_source_protocol'] = False
    elif fault == 'segment':
        g['unresolved']['segments'][6]['id'] = 'test_tuesday'
    elif fault == 'clock':
        g['unresolved']['segments'][6]['original_source_clock_day_counts'] = {'2017-07-04': 294}
    else:
        del u['days']
    monkeypatch.setattr(gate_profile, '_read_pinned', lambda *args: audit)
    with pytest.raises(ValueError, match='^GATE_PREFIX_MISMATCH$'):
        gate_prefix.derive()
