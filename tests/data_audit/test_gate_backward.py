"""Backward packet counts, byte counts and header counts are distinct."""
from copy import deepcopy
from pathlib import Path

import pytest

from tools.data_audit import gate_backward, gate_benchmark, gate_profile, gate_timing, gate_zero


@pytest.fixture(scope='module')
def inputs():
    return (gate_benchmark.read_fields(), gate_profile.read_evidence()[2]['actual_result'],
            gate_zero.load_report(), gate_timing.load_report())


def test_marginals_and_conditional_minima_do_not_read_sources(inputs, monkeypatch):
    def no_open(*args, **kwargs):
        pytest.fail('aggregate inputs already provided')

    monkeypatch.setattr(Path, 'open', no_open)
    report = gate_backward.bounds(*inputs)
    assert report['empty_fwd'] == 33 and report['empty_bwd'] == 55_069
    assert report['zero_bwd_length'] == 331_914
    assert report['has_bwd_zero_length_min'] == 276_845
    assert report['eligible_has_bwd_zero_length_min'] == 272_258
    assert report['conditional_on_reference']
    assert report['daily_excess'] == [3, 0, 5, 64, 33]
    assert report['code01_empty_bwd_min'] == 2_008
    assert report['common_code0_rows_min'] == 983
    assert report['common_code0_minutes_min'] == 885
    assert report['common_code0_trigger_rows_min'] == 938
    assert report['common_code0_trigger_minutes_min'] == 840
    assert report['common_code0_crossing_minutes_min'] == 2
    test = report['days'][1:]
    assert [d['common_code0_rows_min'] for d in test] == [276, 289, 187, 231]
    assert [d['common_code0_minutes_min'] for d in test] == [249, 259, 170, 207]
    assert [d['common_code0_crossing_minutes_min'] for d in test] == [2, 0, 0, 0]


def test_extra_zero_header_is_not_proof_of_protocol_or_empty_direction(inputs):
    # Relax the header margin by one. A coincidental zero header on a
    # nonempty unrelated flow is not evidence for one extra empty row.
    facts, *rest = inputs
    altered = deepcopy(facts)
    altered['daily'][1]['fields']['Bwd Header Length']['zero'] += 1
    report = gate_backward.bounds(altered, *rest)
    assert report['empty_bwd'] == 55_069
    assert report['daily_excess'][1] == 1
    assert report['common_code0_minutes_min'] == 884
    assert report['common_code0_crossing_minutes_min'] == 1


@pytest.mark.parametrize('case', [
    'forward', 'reverse', 'empty', 'packets', 'mean', 'boolean', 'file', 'order',
    'rows', 'source_protocol', 'protocol1', 'excluded', 'date', 'zero', 'timing',
    'protocol_swap', 'exclusion_swap', 'negative', 'missing', 'digest',
])
def test_fields_cannot_be_swapped_or_detached(inputs, case):
    facts, g, zero, timing = deepcopy(inputs)
    f = facts['daily'][1]['fields']
    if case == 'forward':
        f['Fwd Header Length']['zero'] -= 1
    elif case == 'reverse':
        f['Bwd Header Length']['zero'] -= 1
    elif case == 'empty':
        f['Total Bwd packets']['zero'] = f['Total Length of Bwd Packet']['zero']
    elif case == 'packets':
        f['Total Fwd Packet']['zero'] += 1
    elif case == 'mean':
        f['Bwd Packet Length Mean']['zero'] += 1
    elif case == 'boolean':
        f['Bwd Header Length']['zero'] = True
    elif case == 'file':
        facts['daily'][1]['file'] = 'monday.csv'
    elif case == 'order':
        facts['daily'].reverse()
    elif case == 'rows':
        g['files'][1]['rows'] -= 1
    elif case == 'source_protocol':
        g['files'][1]['protocol_counts']['0'] -= 1
    elif case == 'protocol1':
        g['files'][1]['protocol_counts']['1'] -= 1
    elif case == 'excluded':
        g['all_source']['excluded_records'] -= 1
    elif case == 'date':
        facts['daily'][1]['timestamp_min'] = facts['daily'][0]['timestamp_min']
    elif case == 'zero':
        zero['bounds']['segments'][3]['common'][0] += 1
    elif case == 'protocol_swap':
        # Preserve daily total and apparent forward-header equality.
        g['files'][1]['protocol_counts']['1'] += 1
        g['files'][1]['protocol_counts']['6'] -= 1
        f['Fwd Header Length']['zero'] += 1
    elif case == 'exclusion_swap':
        g['files'][1]['excluded_records'] += 1
        g['files'][2]['excluded_records'] -= 1
    elif case == 'negative':
        f['Total Bwd packets']['negative'] += 1
    elif case == 'missing':
        del f['Total Bwd packets']['zero']
    elif case == 'digest':
        zero['report_sha256'] = timing['report_sha256']
    else:
        timing['timeout']['days'][1]['tail_max'] = False
    with pytest.raises(ValueError, match='^GATE_BACKWARD_MISMATCH$'):
        gate_backward.bounds(facts, g, zero, timing)
