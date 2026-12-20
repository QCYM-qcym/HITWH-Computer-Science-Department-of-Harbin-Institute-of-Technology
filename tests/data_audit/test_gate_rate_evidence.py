"""Aggregate-only checks for the five unused-rate flags in this release."""
from copy import deepcopy
from datetime import datetime
from pathlib import Path

import pytest

from tools.data_audit import gate_profile, gate_supply


@pytest.fixture(scope='module')
def evidence():
    old, cfg, audit, _ = gate_profile.read_evidence()
    return old, cfg, audit['actual_result']


def test_reconcile_unused_rate_flags_without_opening_sources(evidence, monkeypatch):
    from tools.data_audit import gate_rate_evidence

    pristine = deepcopy(evidence)
    monkeypatch.setattr(Path, 'open', lambda *a, **k: pytest.fail('unexpected file I/O'))
    marks = gate_rate_evidence.validate(*evidence)
    assert marks == (datetime(2017, 7, 3, 19, 5), datetime(2017, 7, 3, 19, 35),
                     datetime(2017, 7, 3, 19, 50), datetime(2017, 7, 5, 14, 4), datetime(2017, 7, 6, 13))
    assert pristine == evidence


def test_old_eligible_issue_does_not_imply_old_whole_bucket_validity(evidence):
    from tools.data_audit import gate_rate_evidence

    marks = set(gate_rate_evidence.validate(*evidence))
    old, _, result = evidence
    for key, source in ((2, old['minute_audit']['conditional']), (5, result['policies'])):
        for policy in source.values():
            axis = set.union(*(gate_supply._minutes(row['valid_intervals']) for row in policy['segments']))
            assert len(marks & axis) == key


@pytest.mark.parametrize('mutation', [
    'header', 'numeric', 'rate_used', 'file_order', 'source_identity', 'rate_file',
    'timestamp_unit', 'time_claim', 'clock_grid', 'zero', 'positive', 'extra_special',
    'rate_checked', 'nonfinite', 'other_field', 'missing_column', 'missing_cell', 'string_count',
    'same_two_fields_different_rows', 'dropna', 'complete_rows', 'g12', 'old_total',
    'old_policy', 'new_policy', 'daily', 'day_drift', 'zero_bucket', 'double_hit',
    'wrong_scope', 'alternate_policy_run', 'stale_clock', 'offset', 'rewritten_position',
    'noneligible', 'unplaced', 'protected', 'field_map', 'wrong_minimum', 'candidate_width',
    'residual_claim', 'older_invalid_only', 'duplicates', 'false_time_zone',
])
def test_evidence_is_not_generalized_after_any_disagreement(evidence, mutation):
    from tools.data_audit import gate_rate_evidence

    old, cfg, result = deepcopy(evidence)
    time = old['time_only_label_blind_profile']
    profile = old['release_record_profile']['files'][0]
    cross = time['rate_arithmetic_crosscheck'][0]
    legacy = old['minute_audit']
    current = result['policies']['P_U']
    report = current['segments'][2]['all_column_filter_impact']
    if mutation == 'header':
        old['header'].reverse()
    elif mutation == 'numeric':
        cfg['numeric_columns'].append('Flow Bytes/s')
    elif mutation == 'rate_used':
        cfg['columns']['duration'] = 'Flow Packets/s'
    elif mutation == 'field_map':
        cfg['columns'].pop('duration')
    elif mutation == 'wrong_minimum':
        time['files'][0]['duration_raw_min'] = 1
    elif mutation == 'candidate_width':
        result['candidate']['feature_order'][3] = 'Flow Packets/s'
    elif mutation == 'residual_claim':
        result['candidate']['numeric_history_vectors'] = 'COMPUTED'
    elif mutation == 'older_invalid_only':
        legacy['conditional']['P_U']['segments'][2]['eligible_completed_records'] -= 1
    elif mutation == 'duplicates':
        old['release_record_profile']['duplicates']['groups'] = 1
    elif mutation == 'false_time_zone':
        old['release_record_profile']['time_semantics'] = 'UTC'
    elif mutation == 'file_order':
        time['files'].reverse()
    elif mutation == 'source_identity':
        profile['sha256'] = '0' * 64
    elif mutation == 'rate_file':
        cross['file'] = 'wednesday.csv'
    elif mutation == 'timestamp_unit':
        cfg['time']['duration_unit'] = 'ms'
    elif mutation == 'time_claim':
        cfg['time']['interpretation'] = 'CERTIFIED_UTC'
    elif mutation == 'clock_grid':
        cfg['time']['encoded_timestamp_grid_us'] = True
    elif mutation == 'zero':
        time['files'][0]['zero_duration'] -= 1
    elif mutation == 'positive':
        time['zero_duration_numeric_specials']['wednesday.csv']['Flow Bytes/s:positive_infinity'] = True
    elif mutation == 'extra_special':
        time['zero_duration_numeric_specials']['tuesday.csv'] = {'Flow Bytes/s:positive_infinity': 1}
    elif mutation == 'rate_checked':
        cross['counts']['byte_rate_matches_us_formula'] -= 1
    elif mutation == 'nonfinite':
        cross['counts']['nonfinite_rate_inputs'] += 1
    elif mutation == 'other_field':
        profile['fields']['Protocol']['nonfinite'] = 1
    elif mutation == 'missing_column':
        profile['fields'].pop('Flow Bytes/s')
    elif mutation == 'missing_cell':
        profile['fields']['Flow Packets/s']['missing'] = 1
    elif mutation == 'string_count':
        profile['fields']['Flow Bytes/s']['nonfinite'] = '3'
    elif mutation == 'same_two_fields_different_rows':
        profile['source_field_issue_rows'] = 6
    elif mutation == 'dropna':
        profile['dropna_like_rows'] = 3
    elif mutation == 'complete_rows':
        profile['all_column_complete_case_rows'] += 1
    elif mutation == 'g12':
        profile['g12_valid_with_other_field_issue_rows'] -= 1
    elif mutation == 'old_total':
        legacy['all_column_filter_impact']['eligible_records_removed'] = 4
    elif mutation == 'old_policy':
        legacy['conditional']['P_A']['segments'][2]['all_column_filter_impact']['affected_intervals'].pop()
    elif mutation == 'new_policy':
        result['policies']['P_B']['segments'][5]['all_column_filter_impact']['eligible_records_removed'] = True
    elif mutation == 'daily':
        current['days'][0]['all_column_filter_impact']['affected_intervals'].reverse()
    elif mutation == 'day_drift':
        current['days'][0]['day'] = '2017-07-04'
    elif mutation == 'zero_bucket':
        report['buckets_becoming_empty'] = 1
    elif mutation == 'double_hit':
        report['eligible_records_removed'] = 4
    elif mutation == 'wrong_scope':
        report['meaning'] = 'FILTERED'
    elif mutation == 'alternate_policy_run':
        result['policies']['P_A']['segments'][3]['valid_intervals'].pop(0)
    elif mutation == 'stale_clock':
        time['files'][0]['end_dates_under_us'] = {'2017-07-04': 371624}
    elif mutation == 'offset':
        report['affected_intervals'][0]['start'] += 'Z'
    elif mutation == 'rewritten_position':
        report['affected_intervals'][0].update(start='2017-07-03 19:06:00.000000', end='2017-07-03 19:07:00.000000')
    elif mutation == 'noneligible':
        # Even coordinated changes to all impact tables cannot put a mark
        # on the known boundary-tainted first minute of calibration.
        for document, key in ((legacy, 'conditional'), (result, 'policies')):
            entries = [document]
            for policy in document[key].values():
                entries.extend((policy['segments'][2], policy['days'][0]))
            for row in entries:
                row['all_column_filter_impact']['affected_intervals'][0].update(
                    start='2017-07-03 16:56:00.000000', end='2017-07-03 16:57:00.000000')
    elif mutation == 'unplaced':
        result['unplaced_invalid_rows'] = 1
    else:
        result['source_sha_binding'] = 'NOT_VERIFIED'
    with pytest.raises(ValueError, match='^GATE_RATE_MISMATCH$') as error:
        gate_rate_evidence.validate(old, cfg, result)
    assert error.value.__suppress_context__
