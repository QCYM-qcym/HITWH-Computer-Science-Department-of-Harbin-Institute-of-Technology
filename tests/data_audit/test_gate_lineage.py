"""Cross-audit tests use pinned aggregate documents or private in-memory copies only."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import pytest

from tools.data_audit import gate_lineage as check, gate_profile


def test_daily_totals_reconcile_records_without_calling_them_minutes():
    report = check.load_report()
    assert report['gate'] == 'BLOCKED' and report['execution_permitted'] is False
    assert report['source_authentication'] == 'NOT_AUTHENTICATED'
    assert report['model_common_valid_minutes'] is None
    assert report['model_execution'] == report['formal_experiments'] == 'NOT_RUN'
    assert report['profile_sha256'] == gate_profile.REVIEWED_PROFILE_SHA256
    assert report['supply_sha256'] == gate_profile.PINS['2026-10-24-c17-g13u-audit.json']
    view = report['view']
    assert view == dict(days=view['days'], rows=2099976, registered=2095843, outside=4133,
                        eligible=2095389, cross_partition=454, common=2217)
    columns = ('rows', 'outside', 'cross_partition', 'eligible', 'common')
    expected = [(371624, 3650, 409, 367565, 386), (322078, 176, 1, 321901, 454),
                (496641, 113, 38, 496490, 475), (362076, 35, 4, 362037, 452),
                (547557, 159, 2, 547396, 450)]
    for i, (day, counts) in enumerate(zip(view['days'], expected, strict=True), 3):
        assert day == dict(day=f'2017-07-{i:02}', registered=counts[0] - counts[1],
                           **dict(zip(columns, counts, strict=True)))
    assert sum(x['outside_benign'] for x in report['days']) == 4133
    assert sum(x['attempted'] for x in report['days']) == 11979
    assert sum(x['outside_channels']['unresolved'] for x in report['days']) == 8
    assert report['reconciliation'] == dict(g12_eligible_rows=2093891, g13u_added_eligible_rows=1498,
        g12_valid_minutes=1108, g13u_added_valid_minutes=1321, g13u_valid_minutes=2429,
        boundary_invalid_minutes=10, empty_minutes=0, monday_unused_full_minutes=5,
        g12_common_minutes=0, g13u_common_minutes=2217)
    assert [s['added_valid_minutes'] for s in report['segments']] == [102, 66, 95, 268, 281, 251, 258]
    digest = report.pop('report_sha256')
    encoded = json.dumps(report, allow_nan=False, sort_keys=True, separators=(',', ':')).encode()
    assert digest == check.REVIEWED_SHA256 == sha256(encoded).hexdigest()
    assert len(encoded) < 16384 and b'.csv' not in encoded


@pytest.mark.parametrize('change', [
    'label_blind', 'one_minute_late', 'rounded_end', 'wrong_support_claim', 'old_day_boundary',
    'same_size_gap_shift', 'extra_precision', 'old_h15', 'new_h30', 'old_pairs',
    'original_zero_group', 'original_zero_position', 'legacy_eligible', 'legacy_current',
    'legacy_zero_count_bool', 'legacy_joint_truth', 'legacy_misplaced_reason',
    'same_zero_total_wrong_day', 'misplaced_day_channels', 'wrong_segment_label',
    'rounded_fraction', 'old_attempted_claim',
])
def test_projection_rejects_contradictory_inputs_even_before_digest(change, monkeypatch):
    profile, evidence = gate_profile.report_and_evidence()
    old, _, audit, _ = evidence
    timing = old['time_only_label_blind_profile']
    legacy = old['minute_audit']
    scope = old['protocol0_investigation']['post_registration_protocol0_label_crosscheck']
    times = timing['time_only_candidate_supply']
    if change == 'label_blind':
        timing['label_or_attempted_values_used'] = True
    elif change == 'one_minute_late':
        timing['files'][0]['min_start'] = '2017-07-03 11:56:00.000001'
    elif change == 'rounded_end':
        timing['files'][1]['max_end_under_us'] = '2017-07-04 19:59:59.999999'
    elif change == 'wrong_support_claim':
        timing['files'][2]['record_support_inner_full_minute_candidate']['calendar_minutes'] += 1
    elif change == 'old_day_boundary':
        timing['candidate_registration']['segments'][4]['end'] = '2017-07-05 20:09:00'
    elif change == 'same_size_gap_shift':
        times[3]['boundary_tainted_minute_keys'] = ['2017-07-04 11:54:00']
    elif change == 'extra_precision':
        timing['files'][0]['min_start'] += '1'
    elif change == 'old_h15':
        times[3]['history_valid_upper_after_time_boundary_taint_only']['15'] -= 1
    elif change == 'new_h30':
        audit['actual_result']['policies']['P_B']['days'][0]['common_input_valid'] = 385
    elif change == 'old_pairs':
        legacy['files'][1]['label_category_counts'][0]['rows'] -= 1
    elif change == 'original_zero_group':
        scope['registered_segments'][-1]['label_category_counts'][1]['label'] = 'BENIGN'
    elif change == 'original_zero_position':
        scope['outside_registered_candidate_rows_by_file']['monday.csv'] -= 1
    elif change == 'legacy_eligible':
        legacy['files'][2]['eligible_completed_records'] += 1
    elif change == 'legacy_current':
        legacy['conditional']['P_A']['segments'][0]['valid_intervals'].pop()
    elif change == 'legacy_zero_count_bool':
        legacy['conditional']['P_A']['segments'][0]['history']['15']['input_valid'] = False
    elif change == 'legacy_joint_truth':
        legacy['label_category_counts'][0]['rows'] -= 1
    elif change == 'legacy_misplaced_reason':
        legacy['conditional']['P_B']['segments'][0]['flow_reasons']['invalid_unsupported_protocol'] += 1
    elif change == 'same_zero_total_wrong_day':
        side = audit['actual_result']['unresolved']['all_source']['original_source_clock_day_counts']
        side['2017-07-03'] += 1
        side['2017-07-04'] -= 1
    elif change == 'misplaced_day_channels':
        items = audit['actual_result']['unresolved']['segments']
        items[1]['eligible_record_count'] -= 1
        items[2]['eligible_record_count'] += 1
        for policy in legacy['conditional'].values():
            policy['segments'][1]['eligible_completed_records'] += 1
            policy['segments'][2]['eligible_completed_records'] -= 1
    elif change == 'wrong_segment_label':
        audit['actual_result']['unresolved']['segments'][-1]['original_labels']['Portscan'] = 1
    elif change == 'rounded_fraction':
        zero = scope['registered_segments'][2]
        zero['protocol0_rows_completing_in_range'] = float(zero['protocol0_rows_completing_in_range'])
    elif change == 'old_attempted_claim':
        scope['policy_changed'] = True
    monkeypatch.setattr(gate_profile, 'report_and_evidence', lambda: (profile, evidence))
    with pytest.raises((ValueError, gate_profile.ProfileError)):
        check._report()


def test_no_inputs_or_path_leaks(monkeypatch, capsys):
    assert check.main(['unused.csv']) == 2
    assert capsys.readouterr() == ('', 'GATE_LINEAGE_NO_ARGUMENTS_EXPECTED\n')
    def fail():
        raise FileNotFoundError('never publish this')
    monkeypatch.setattr(gate_profile, 'report_and_evidence', fail)
    assert check.main([]) == 2
    assert capsys.readouterr() == ('', 'GATE_LINEAGE_UNAVAILABLE\n')


def test_snapshot_exactly_matches_cli():
    run = subprocess.run([sys.executable, '-B', '-m', 'tools.data_audit.gate_lineage'],
                         capture_output=True, encoding='utf8', timeout=30)
    assert run.returncode == 0 and run.stderr == ''
    assert json.loads(run.stdout) == check.load_report()
    snapshot = Path(__file__).resolve().parents[2] / 'docs/research/2026-12-21-daily-lineage.json'
    assert snapshot.read_text(encoding='utf8') == run.stdout
