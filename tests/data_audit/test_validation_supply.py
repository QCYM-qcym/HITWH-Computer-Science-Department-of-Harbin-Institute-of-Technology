"""Artificial seven-segment D4 check against an independent window count."""
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
import pytest

from tests.core.release_input_cases import make_config, make_upstream
from tests.data_audit.test_gate_population import _artificial_population
from tools.data_audit import gate_binding, gate_contrasts, gate_population
from traffic_anomaly import release_inputs, release_minute_contract as codec


def _oracle(position):
    # Only the validation segment, in local coordinates. Index 6 has no
    # source row to relabel. A sample requires 30 past rows and its endpoint.
    valid = np.arange(40) != 6
    common = sliding_window_view(valid, 31).all(axis=-1)
    assert np.flatnonzero(common).tolist() == [7, 8, 9]  # starts, ending at 37, 38, 39
    full, current = {}, {}
    for policy, attempted in (('P_U', 'unknown'), ('P_B', 'normal'), ('P_A', 'attack')):
        labels = np.full(40, 'normal', dtype='U7')
        if valid[position]:
            labels[position] = attempted
        windows = sliding_window_view(valid & (labels == 'normal'), 31)
        full[policy] = int(windows.all(axis=-1).sum())
        endpoints = labels[30:][common]
        current[policy] = {kind: int((endpoints == kind).sum()) for kind in ('normal', 'attack', 'unknown')}
    return full, current


@pytest.mark.parametrize('position', range(40))
def test_validation_attempted_single_position_preserves_current_and_requires_normal_history(position):
    full, current = _oracle(position)
    minutes, segments, legacy = _artificial_population(extra_attempted=(1, position, 0))
    measured = gate_population._measure(minutes, segments)
    gate_population._compare(measured, legacy)
    summary = gate_population._summarize_measured(measured)
    assert {p: s['validation_normal'] for p, s in summary.items()} == full
    assert {p: s['validation_labels'] for p, s in summary.items()} == current

    raw = codec.decode_release_minute_package(dict(codec.encode_release_minute_package(minutes, segments)))
    saved = release_inputs.prepare_release_inputs(raw, make_config())
    report = gate_contrasts.review_ae_contrasts(raw, saved)
    assert report['gate'] == 'BLOCKED' and report['execution_permitted'] is False
    assert report['model_execution'] == 'NOT_RUN' and report['model_common_valid_minutes'] is None
    assert report['replay_status'] == 'MATCHED' and report['source_authentication'] == 'NOT_AUTHENTICATED'
    assert report['qualification_counts'].keys() == current.keys()
    for policy, observed in report['qualification_counts'].items():
        assert {k: observed['validation_current_' + k] for k in current[policy]} == current[policy]
    assert report['missing_supply'] == ([] if full['P_U'] else ['validation_normal'])
    assert report['status'] == ('INPUTS_REVIEWED' if full['P_U'] else 'INSUFFICIENT_SUPPLY')
    assert report['validation_full_history_normal'] == full
    assert all(type(n) is int for n in report['validation_full_history_normal'].values())
    gate_binding._compare_counts(summary, report['qualification_counts'], report['validation_full_history_normal'])


def test_two_attempted_minutes_remove_union_of_validation_windows():
    # Validation local minute 6 is invalid. H30 ends at 37, 38, 39,
    # spanning [7,37], [8,38], [9,39]. Attempted at 7 and 8 excludes
    # two distinct windows, leaving one; summing both impacts would leave zero.
    attempted = ('unknown', 'normal', 'attack')
    raw = make_upstream(continuous=True, invalid_indices=(54,),
                        label_overrides={55: attempted, 56: attempted})
    saved = release_inputs.prepare_release_inputs(raw, make_config())
    assert [i - 48 for i in range(48, 88) if saved.minutes.common_valid[i]] == [37, 38, 39]
    report = gate_contrasts.review_ae_contrasts(raw, saved)
    assert report['validation_full_history_normal'] == dict(P_U=1, P_B=3, P_A=1)
    for counts in report['qualification_counts'].values():
        assert {kind: counts['validation_current_' + kind]
                for kind in ('normal', 'attack', 'unknown')} == dict(normal=3, attack=0, unknown=0)
    # This existing artificial factory has no test attack. Validation still has
    # one full normal window; double subtraction must not add validation_normal.
    assert report['missing_supply'] == ['test_attack']
