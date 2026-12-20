"""Check the published five-file / seven-segment daily ledger without source files."""
from copy import deepcopy

import pytest

from tools.data_audit import gate_profile


@pytest.fixture(scope='module')
def evidence():
    return gate_profile.read_evidence()


def test_seven_segments_cover_the_daily_records_including_crossings(evidence):
    from tools.data_audit import gate_days

    old, config, audit, _ = evidence
    days = gate_days.summarize(old, config, audit['actual_result'])
    expected = [
        (371624, 3650, 409, 0, 1403, 2243, 4),
        (322078, 176, 1, 39, 110, 65, 1),
        (496641, 113, 38, 5876, 15, 98, 0),
        (362076, 35, 4, 1997, 16, 17, 2),
        (547557, 159, 2, 4067, 104, 54, 1),
    ]
    for i, (day, row) in enumerate(zip(days, expected, strict=True), 3):
        n, outside, cross, attempted, tcp, udp, zero = row
        assert day == dict(day=f'2017-07-{i:02}', rows=n, registered=n-outside, outside=outside,
            cross_partition=cross, eligible=n-outside-cross, outside_benign=outside, attempted=attempted,
            outside_channels=dict(tcp=tcp, udp=udp, known_other=0, unresolved=zero))
    assert sum(d['outside'] for d in days) == 4133
    assert sum(d['cross_partition'] for d in days) == 454
    assert sum(d['eligible'] for d in days) == 2095389
    gate_profile.require_reviewed(gate_profile.report())


@pytest.mark.parametrize('case', [
    'category_swap', 'end_day', 'start_day', 'different_policy', 'outside_attack',
    'bool_crossing', 'float_channel', 'file_ordinal', 'file_clock', 'segment_date',
    'outside_channel', 'negative_channel', 'wrong_protocol', 'wrong_crossing',
    'mask_crossing', 'registered_transfer', 'outside_day', 'unplaced', 'empty_class',
    'old_total_label', 'old_total_category', 'old_float_label', 'flag_not_true', 'false_zero',
])
def test_profile_rejects_inconsistent_days_before_projecting_summary(evidence, case):
    old, config, audit, author = deepcopy(evidence)
    result = audit['actual_result']
    capture = old['time_only_label_blind_profile']
    tuesday = result['files'][1]
    rows = result['record_channels']['segments']
    policies = result['policies']
    if case == 'category_swap':
        # Preserve all three policy totals, global marginals and daily
        # Attempted counts. Tuesday now has three category-2 rows from two.
        for policy in policies.values():
            for index, delta in ((3, 1), (4, -1)):
                cats = policy['segments'][index]['source_attempted_categories']
                cats['0'] -= delta
                cats['2'] += delta
    elif case in ('start_day', 'end_day'):
        key = 'start_dates' if case == 'start_day' else 'end_dates_under_us'
        capture['files'][1][key] = {'2017-07-04': 322077, '2017-07-05': 1}
    elif case == 'different_policy':
        counts = policies['P_A']['segments'][3]['source_labels']
        counts['BENIGN'] += 1
        counts['FTP-Patator'] -= 1
    elif case == 'outside_attack':
        for policy in policies.values():
            counts = policy['segments'][3]['source_labels']
            counts['BENIGN'] += 1
            counts['FTP-Patator'] -= 1
    elif case == 'bool_crossing':
        tuesday['flow_reasons']['cross_partition'] = True
    elif case == 'float_channel':
        raw = rows[0]['raw_protocol_channels']
        raw['known_other'] = float(raw['known_other'])
    elif case == 'file_ordinal':
        capture['files'][1]['file'] = 'friday.csv'
    elif case == 'file_clock':
        capture['files'][1]['max_end_under_us'] = '2017-07-05 00:00:00.000000'
    elif case == 'segment_date':
        for obj in (config, old):
            obj['candidate_registration']['segments'][3]['start'] = '2017-07-03 23:59:00'
    elif case == 'outside_channel':
        tuesday['unresolved']['excluded_reasons']['outside_candidate_ranges'] = 2
    elif case == 'negative_channel':
        # Keep channel totals but assign more UDP to the registered day
        # than appeared in its source file.
        for field in ('raw_protocol_channels', 'eligible_protocol_channels'):
            rows[3][field]['udp'] += 100
            rows[3][field]['tcp'] -= 100
    elif case == 'wrong_protocol':
        tuesday['protocol_counts']['6'] -= 1
        tuesday['protocol_counts']['17'] += 1
    elif case == 'wrong_crossing':
        capture['time_only_candidate_supply'][1]['boundary_crossing_rows_ending_in_range'] -= 1
    elif case == 'mask_crossing':
        rows[1]['eligible_completed_records'] += 1
        rows[2]['eligible_completed_records'] -= 1
    elif case == 'registered_transfer':
        capture['time_only_candidate_supply'][0]['released_rows_completing_in_range'] += 1
        capture['time_only_candidate_supply'][1]['released_rows_completing_in_range'] -= 1
    elif case == 'outside_day':
        capture['outside_candidate_completion_rows']['tuesday.csv'] -= 1
    elif case == 'unplaced':
        result['unplaced_invalid_rows'] = 1
    elif case == 'old_total_label':
        labels = old['release_record_profile']['labels']
        labels['FTP-Patator'] -= 1
        labels['SSH-Patator'] += 1
    elif case == 'old_total_category':
        labels = old['release_record_profile']['attempted_categories']
        labels['2'] -= 1
        labels['3'] += 1
    elif case == 'old_float_label':
        old['release_record_profile']['files'][1]['labels']['BENIGN'] = 315106.
    elif case == 'flag_not_true':
        rows[0]['raw_channel_conservation'] = 1
    elif case == 'false_zero':
        result['unresolved_source_protocol'] = False
    else:
        rows[1]['raw_protocol_channels']['extra'] = 0
    with pytest.raises(gate_profile.ProfileError):
        gate_profile._check(old, config, audit, author)


def test_malformed_metadata_fails_with_a_constant_code(evidence):
    from tools.data_audit import gate_days

    old, config, audit, _ = evidence
    with pytest.raises(ValueError, match='^GATE_DAY_MISMATCH$') as error:
        gate_days.summarize(old, config, {'private': 'private/source'})
    assert error.value.__suppress_context__
