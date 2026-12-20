"""Invented CSV rows and aggregate-only public evidence. No file ingestion or fit."""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from tests.core.release_minute_package_cases import make_result
from tools.data_audit import c17_g13u, gate_population as population, gate_profile
from traffic_anomaly._release_minutes import ReleaseSegment
from traffic_anomaly.release_minute_contract import encode_release_minute_package


@pytest.fixture(scope='module')
def fixture():
    return _artificial_population()


def _artificial_population(*, extra_attempted=None, tainted=False, mixed=False, issues=()):
    # Five artificial sources. A second, independent counter ledger supplies
    # the historical G13U functions without ever opening a ZIP, CSV or database.
    parts, specs, ledger, sources = [], [], {}, [[] for _ in range(5)]
    first = datetime(2026, 1, 1)
    minute = timedelta(minutes=1)
    roles = ('train', 'validation', 'calibration', 'test', 'test', 'test', 'test')
    for j, role in enumerate(roles):
        start = first + (j * 40 * minute if j < 3 else timedelta(days=j - 2))
        segment = ReleaseSegment(f'invented-{j}', role, start, start + 40 * minute)
        parts.append(segment)
        spec = dict(id=segment.id, role=role, source_labels=Counter(), source_categories=Counter())
        specs.append(spec)
        for k in range(40):
            stamp = start + k * minute
            slot = ledger[stamp] = c17_g13u._new_bucket(segment.id)
            if (j, k) in ((1, 6), (4, 5)):
                continue
            # Train sorted counts [1] * 9 + [11] yield Q90 exactly 2.
            count = 11 if (j, k) == (0, 39) else 3 if k == 32 and j >= 3 else 2 if k == 34 and j >= 3 else 1
            for n in range(count):
                values = dict(id=str(j * 10000 + k * 100 + n), Timestamp=stamp.strftime('%Y-%m-%d %H:%M:%S.%f'))
                channel = 'unresolved' if k in (32, 34) else 'tcp'
                values['Protocol'] = '0' if channel == 'unresolved' else '6'
                labels = ('normal',) * 3
                if ((j, k, n) in ((3, 32, 0), (5, 34, 0), extra_attempted)
                        or mixed and (j, k, n) in ((3, 32, 1), (6, 32, 0))):
                    values.update({'Label': 'Botnet - Attempted', 'Attempted Category': '0'})
                    labels = ('unknown', 'normal', 'attack')
                if (j, k, n) in ((3, 36, 0), (5, 34, 1)):
                    values['Label'] = 'Portscan'
                    labels = ('attack',) * 3
                    slot['definite_attack'] = True
                slot['raw'] += 1
                slot['raw_channels'][channel] += 1
                if (j, k, n) in issues:
                    values.update({'Flow Packets/s': 'Infinity', 'Flow Bytes/s': 'Infinity'})
                spec['source_labels'][values.get('Label', 'BENIGN')] += 1
                spec['source_categories'][values.get('Attempted Category', '-1')] += 1
                sources[max(0, j - 2)].append(values)
                if tainted and j == 6 and (k == 34 or (k == 32 and n == 0)):
                    values['Total Fwd Packet'] = '0.5'
                    slot['tainted'] = True
                    continue
                slot['n'] += 1
                slot['other_field_issues'] += 'Flow Packets/s' in values
                slot['attempted'] += labels[0] == 'unknown'
                slot['eligible_channels'][channel] += 1
                for policy, kind in zip(c17_g13u.POLICIES, labels, strict=True):
                    slot['policies'][policy][kind] += 1
    reports = {p: c17_g13u._policy_report(p, specs, ledger) for p in c17_g13u.POLICIES}
    channels, unresolved = [], []
    for s in parts:
        selected = {t: b for t, b in ledger.items() if b['segment'] == s.id}
        summary = c17_g13u._channel_summary(selected)
        channels.append(dict(id=s.id, role=s.role, **summary))
        counts = c17_g13u._unresolved_accumulator()
        counts.update(record_count=summary['raw_protocol_channels']['unresolved'],
                      eligible_record_count=summary['eligible_protocol_channels']['unresolved'])
        unresolved.append(dict(id=s.id, role=s.role, **c17_g13u._diagnostic(counts, selected)))
    segments = tuple(parts)
    minutes = make_result(tuple(tuple(group) for group in sources), segments)
    encode_release_minute_package(minutes, segments)
    return minutes, segments, dict(policies=reports, record_channels=dict(segments=channels),
                                   all_column_filter_impact=c17_g13u.payload._filter_impact(ledger, ledger),
                                   unresolved=dict(segments=unresolved))


def test_release_qualifications_match_original_audit_on_constructed_aggregate(fixture):
    minutes, segments, expected = fixture
    observed = population._measure(minutes, segments)
    population._compare(observed, expected)
    u, b, a = (observed['policies'][k] for k in c17_g13u.POLICIES)
    assert [s['common_input_valid'] for s in u['segments']] == [10, 3, 10, 10, 4, 10, 10]
    assert u['segments'][1]['history']['15']['normal_eligible'] == 18
    assert u['segments'][3]['common_label_counts'] == dict(normal=8, attack=1, unknown=1)
    assert u['segments'][3]['common_normal'] == 2
    assert u['segments'][5]['common_attack_excluded_by_attempted'] == 1
    assert b['segments'][5]['common_attack_excluded_by_attempted'] == 0
    assert a['segments'][3]['common_attack_present'] == 2
    assert [p['high_completion']['threshold'] for p in (u, b, a)] == [2., 2., 2.]
    assert [p['high_completion']['test_high_normal'] for p in (u, b, a)] == [2, 3, 2]
    assert u['high_completion']['test_ordinary_normal'] == 29
    assert u['high_completion']['unresolved_overlap']['test_high_normal_with_unresolved'] == 2
    summary = population._summarize_measured(observed)
    assert summary['P_U'] == dict(train_normal=10, validation_normal=3, calibration_normal=10,
        validation_common=3, validation_labels=dict(normal=3, attack=0, unknown=0),
        test_common=34, test_labels=dict(normal=31, attack=1, unknown=2),
        threshold=2., test_high_normal=2, test_ordinary_normal=29)
    assert summary['P_B']['test_labels'] == dict(normal=32, attack=2, unknown=0)
    assert summary['P_A']['test_labels'] == dict(normal=31, attack=3, unknown=0)


def test_raw_label_mixture_cannot_move_between_identically_classified_minutes():
    original, segments, source = _artificial_population(mixed=True)
    assert original.label_kind_counts[0] == (294, 2, 4)
    buckets = list(original.bucket_counts)
    assert buckets[152].label_kind_counts[0] == (1, 0, 2)
    assert buckets[272].label_kind_counts[0] == (2, 0, 1)
    buckets[152], buckets[272] = buckets[272], buckets[152]
    moved = replace(original, bucket_counts=tuple(buckets))
    assert moved.source_sha256 == original.source_sha256 and moved.label_kinds == original.label_kinds
    assert encode_release_minute_package(original, segments) != encode_release_minute_package(moved, segments)
    before, after = (population._measure(m, segments) for m in (original, moved))
    for key in ('record_channels', 'unresolved', 'policies'):
        assert before[key] == after[key]
    population._compare(before, source)
    with pytest.raises(ValueError, match='^GATE_POPULATION_MISMATCH$'):
        population._compare(after, source)


def test_excluded_attempted_row_still_counts_as_raw_source_label():
    minutes, segments, reference = _artificial_population(tainted=True, extra_attempted=(6, 34, 0))
    assert not minutes.source_valid[-6] and minutes.bucket_counts[-6].eligible_records == 0
    measured = population._measure(minutes, segments)
    population._compare(measured, reference)
    counts = measured['record_labels']['segments'][-1]['label_kind_counts']
    assert counts == ((42, 0, 1), (43, 0, 0), (42, 1, 0))
    for row in reference['policies'].values():
        row['segments'][-1].update(source_labels={'BENIGN': 43}, source_attempted_categories={'-1': 43})
    with pytest.raises(ValueError, match='^GATE_POPULATION_MISMATCH$'):
        population._compare(measured, reference)


@pytest.mark.parametrize('change', [
    'missing', 'empty', 'float', 'bool', 'unknown_label', 'unknown_category', 'inconsistent_category',
    'other_policy', 'wrong_total', 'missing_measurement', 'wrong_axis', 'attempted_as_attack',
    'short', 'missing_category', 'nonpositive', 'secondary_float', 'observed_bool',
])
def test_segment_record_labels_require_consistent_source_marginals(fixture, change):
    minutes, segments, original = fixture
    measured = population._measure(minutes, segments)
    source = deepcopy(original)
    rows = [policy['segments'][3] for policy in source['policies'].values()]
    for row in rows:
        if change == 'missing':
            del row['source_labels']
        elif change == 'empty':
            row['source_labels'] = {}
        elif change == 'missing_category':
            del row['source_attempted_categories']
        elif change == 'nonpositive':
            row['source_attempted_categories']['1'] = 0
        elif change == 'float':
            row['source_labels']['Portscan'] = 1.0
        elif change == 'bool':
            row['source_attempted_categories']['0'] = True
        elif change == 'unknown_label':
            row['source_labels']['unknown'] = row['source_labels'].pop('BENIGN')
        elif change == 'unknown_category':
            row['source_attempted_categories']['99'] = row['source_attempted_categories'].pop('0')
        elif change == 'inconsistent_category':
            row['source_attempted_categories'] = {'-1': 43}
        elif change == 'wrong_total':
            row['raw_completed_records'] = 42
        elif change == 'attempted_as_attack':
            row['source_labels'] = {'BENIGN': 41, 'Portscan': 2}
            row['source_attempted_categories'] = {'-1': 43}
    if change == 'other_policy':
        rows[2]['source_labels']['DDoS'] = rows[2]['source_labels'].pop('Portscan')
    elif change == 'missing_measurement':
        measured.pop('record_labels', None)
    elif change == 'wrong_axis':
        rows[0]['role'] = 'train'
    elif change == 'short':
        source['policies']['P_B']['segments'].pop()
    elif change == 'secondary_float':
        rows[1]['source_attempted_categories']['0'] = 1.0
    elif change == 'observed_bool':
        row = measured['record_labels']['segments'][3]
        pu, pb, pa = row['label_kind_counts']
        row['label_kind_counts'] = (pu, (42, True, 0), pa)
    with pytest.raises(ValueError, match='^GATE_POPULATION_MISMATCH$'):
        population._compare(measured, source)


def test_moved_unresolved_bucket_rejected_despite_matching_totals_and_labels(fixture):
    original, segments, expected = fixture

    def swap(rows):
        rows = list(rows)
        rows[32], rows[33] = rows[33], rows[32]
        return tuple(rows)

    moved = replace(original, values=swap(original.values), bucket_counts=swap(original.bucket_counts))
    assert moved.source_sha256 == original.source_sha256 and moved.source_bytes == original.source_bytes
    assert encode_release_minute_package(moved, segments) != encode_release_minute_package(original, segments)
    before, after = (population._measure(m, segments) for m in (original, moved))
    assert before['record_channels'] == after['record_channels']
    assert before['policies'] == after['policies']
    with pytest.raises(ValueError, match='^GATE_POPULATION_MISMATCH$'):
        population._compare(after, expected)
    a, b = (m['unresolved']['segments'][0] for m in (before, after))
    assert a['count_histogram'] == b['count_histogram'] == {'0': 38, '1': 2}
    assert a['occupied_intervals'] != b['occupied_intervals']
    assert population._summarize_measured(before) == population._summarize_measured(after)


def test_unresolved_counts_include_invalid_and_partly_excluded_minutes():
    minutes, segments, reference = _artificial_population(tainted=True)
    measured = population._measure(minutes, segments)
    population._compare(measured, reference)
    # Two raw occupied minutes, both invalid. The first still has two eligible rows.
    assert not minutes.source_valid[-8] and not minutes.source_valid[-6]
    row = measured['unresolved']['segments'][-1]
    assert row['occupied_minutes'] == 2 and row['eligible_occupied_minutes'] == 1
    assert row['count_histogram'] == {'0': 38, '2': 1, '3': 1}
    assert row['eligible_count_histogram'] == {'0': 39, '2': 1}
    assert [r['start'] for r in row['occupied_intervals']] == [
        '2026-01-05 00:32:00.000000', '2026-01-05 00:34:00.000000']
    assert row['record_count'] == 5 and row['eligible_record_count'] == 2
    public = population._summarize_measured(measured)
    assert set(public) == {'P_U', 'P_B', 'P_A'}
    assert all(set(r) == {'train_normal', 'validation_normal', 'validation_common', 'validation_labels',
                          'calibration_normal', 'test_common', 'test_labels', 'threshold',
                          'test_high_normal', 'test_ordinary_normal'} for r in public.values())


@pytest.mark.parametrize('key', ['count_histogram', 'eligible_count_histogram'])
def test_same_occupied_minutes_and_record_sum_do_not_replace_histogram(fixture, key):
    minutes, segments, expected = fixture
    changed = deepcopy(expected)
    row = changed['unresolved']['segments'][3]
    assert row[key] == {'0': 38, '2': 1, '3': 1}
    row[key] = {'0': 38, '1': 1, '4': 1}
    with pytest.raises(ValueError, match='^GATE_POPULATION_MISMATCH$'):
        population._compare(population._measure(minutes, segments), changed)


@pytest.mark.parametrize('change', ['missing_key', 'both_missing', 'both_renamed', 'wrong_domain',
                                    'swapped', 'both_swapped', 'extra_row', 'short', 'both_short',
                                    'float', 'absent', 'missing_measurement'])
def test_trajectory_uses_fixed_fields_in_order_and_only_registered_segments(fixture, change):
    minutes, segments, original = fixture
    measured = population._measure(minutes, segments)
    source = deepcopy(original)
    rows = source['unresolved']['segments']
    if change == 'missing_key':
        del measured['unresolved']['segments'][2]['occupied_intervals']
    elif change in ('both_missing', 'both_renamed'):
        for projection in (source, measured):
            row = projection['unresolved']['segments'][1]
            value = row.pop('eligible_count_histogram')
            if change == 'both_renamed':
                row['unknown_histogram'] = value
    elif change == 'wrong_domain':
        source['unresolved'] = {'all_source': {'segments': rows}}
    elif change in ('swapped', 'both_swapped'):
        rows[5], rows[6] = rows[6], rows[5]
        if change == 'both_swapped':
            observed = measured['unresolved']['segments']
            observed[5], observed[6] = observed[6], observed[5]
    elif change == 'extra_row':
        rows.append(rows[-1])
    elif change in ('short', 'both_short'):
        rows.pop()
        if change == 'both_short':
            measured['unresolved']['segments'].pop()
    elif change == 'float':
        rows[0]['occupied_minutes'] = 2.0
    elif change == 'missing_measurement':
        del measured['unresolved']
    else:
        source['unresolved'] = None
    with pytest.raises(ValueError, match='^GATE_POPULATION_MISMATCH$'):
        population._compare(measured, source)


@pytest.mark.parametrize('path', [
    ('policies', 'P_U', 'segments', 0, 'history', '15', 'normal_eligible'),
    ('policies', 'P_B', 'segments', 2, 'history', '30', 'current_label_counts', 'normal'),
    ('policies', 'P_A', 'segments', 4, 'valid_intervals', 1, 'start'),
    ('policies', 'P_U', 'segments', 5, 'common_attack_excluded_by_attempted'),
    ('policies', 'P_B', 'high_completion', 'high_intervals', 0, 'minutes'),
    ('policies', 'P_A', 'high_completion', 'test_ordinary_normal'),
    ('policies', 'P_U', 'high_completion', 'unresolved_overlap', 'test_high_normal_with_unresolved'),
    ('record_channels', 'segments', 4, 'eligible_protocol_channels', 'unresolved'),
    ('unresolved', 'segments', 2, 'id'),
    ('unresolved', 'segments', 1, 'role'),
    ('unresolved', 'segments', 0, 'calendar_minutes'),
    ('unresolved', 'segments', 0, 'record_count'),
    ('unresolved', 'segments', 6, 'eligible_record_count'),
    ('unresolved', 'segments', 4, 'occupied_minutes'),
    ('unresolved', 'segments', 4, 'eligible_occupied_minutes'),
    ('unresolved', 'segments', 3, 'occupied_intervals', 0, 'minutes'),
    ('unresolved', 'segments', 5, 'eligible_count_histogram', '3'),
])
def test_changed_segment_population_does_not_pass(fixture, path):
    minutes, segments, original = fixture
    changed = deepcopy(original)
    target = changed
    for name in path[:-1]:
        target = target[name]
    target[path[-1]] = True  # Reject boolean stand-ins even where the original value is 1.
    with pytest.raises(ValueError):
        population._compare(population._measure(minutes, segments), changed)


def test_public_reference_summary_exposes_no_clock_or_source_rows():
    profile, evidence = gate_profile.report_and_evidence()
    expected = population._summary(evidence[2])
    assert profile['profile_sha256'] == gate_profile.REVIEWED_PROFILE_SHA256
    assert expected['P_U'] == dict(train_normal=150, validation_normal=88, calibration_normal=148,
        validation_common=88, validation_labels=dict(normal=88, attack=0, unknown=0),
        test_common=1831, test_labels=dict(normal=1128, attack=266, unknown=437),
        threshold=1687.8, test_high_normal=27, test_ordinary_normal=1101)
    assert expected['P_B']['test_high_normal'] == 33
    assert expected['P_A']['test_labels']['attack'] == 703


def test_only_published_inputs_are_admitted_and_structure_is_checked_first(fixture, monkeypatch):
    minutes, segments, _ = fixture
    profile = gate_profile.report()
    forged = replace(minutes, source_bytes=tuple(r['bytes'] for r in profile['resources']),
                     source_sha256=tuple(r['sha256'] for r in profile['resources']))
    for item in (minutes, forged):
        with pytest.raises(ValueError, match='^GATE_POPULATION_MISMATCH$'):
            population.verify_population(item, segments)
    monkeypatch.setattr(gate_profile, 'report_and_evidence', lambda: pytest.fail('invalid minutes passed codec'))
    with pytest.raises(ValueError, match='^GATE_POPULATION_MISMATCH$'):
        population.verify_population(replace(minutes, raw_records=0), segments)


def test_unavailable_evidence_has_one_safe_error(fixture, monkeypatch):
    minutes, segments, _ = fixture

    def fail():
        raise OSError('private path')

    monkeypatch.setattr(gate_profile, 'report_and_evidence', fail)
    with pytest.raises(ValueError, match='^GATE_POPULATION_MISMATCH$'):
        population.verify_population(minutes, segments)


def test_rewriting_profile_to_match_invented_minutes_keeps_the_checked_digest_invalid(fixture, monkeypatch):
    minutes, segments, _ = fixture
    profile, evidence = gate_profile.report_and_evidence()
    profile['source_rows'] = minutes.raw_records
    for row, size, digest in zip(profile['resources'], minutes.source_bytes, minutes.source_sha256, strict=True):
        row.update(bytes=size, sha256=digest)
    for row, s in zip(profile['segments'], segments, strict=True):
        row.update(id=s.id, role=s.role, start=s.start.isoformat(), end=s.end.isoformat())
    monkeypatch.setattr(gate_profile, 'report_and_evidence', lambda: (profile, evidence))
    monkeypatch.setattr(population, '_measure', lambda *args: pytest.fail('unreviewed aggregate entered measurement'))
    with pytest.raises(ValueError, match='^GATE_POPULATION_MISMATCH$'):
        population.verify_population(minutes, segments)


@pytest.mark.parametrize('segment,minute', [(0, 0), (2, 0), (6, 29)], ids=['train', 'calibration', 'test'])
def test_pre_warmup_label_changes_only_the_appropriate_supply(fixture, segment, minute):
    original, segments, _ = fixture
    changed, parts, reference = _artificial_population(extra_attempted=(segment, minute, 0))
    assert parts == segments and original.source_sha256 != changed.source_sha256
    assert original.values == changed.values and original.source_valid == changed.source_valid
    before = population._measure(original, segments)
    after = population._measure(changed, segments)
    population._compare(after, reference)
    # P_B still counts this source label as normal, so the entire projection
    # must survive. Neither the new P_U unknown nor the P_A attack is a
    # common endpoint. Its role in the past 30 minutes depends on the stage.
    assert before['policies']['P_B'] == after['policies']['P_B']
    for policy, label in (('P_U', 'unknown'), ('P_A', 'attack')):
        old, new = before['policies'][policy], after['policies'][policy]
        for j, (a, b) in enumerate(zip(old['segments'], new['segments'], strict=True)):
            if j != segment:
                assert a == b
        row = new['segments'][segment]
        assert row[label] == 1 and row['common_label_counts'] == dict(normal=10, attack=0, unknown=0)
        assert row['history']['15']['normal_eligible'] == (14 if segment == 6 else 24)
        assert row['common_normal'] == (0 if segment == 6 else 9)
        assert row['eligible_normal_supply'] == (10 if segment == 6 else 9)
        if segment == 0:
            # Dropping only training endpoint 30 leaves eight 1s and one
            # 11. Q90 is exactly 3, so all formerly high counts now tie.
            high = new['high_completion']
            assert high['training_eligible'] == 9 and high['threshold'] == 3.
            assert high['test_high_normal'] == 0 and high['test_ordinary_normal'] == high['test_normal']
        else:
            assert new['high_completion'] == old['high_completion']
    if segment == 6:
        assert population._summarize_measured(before) == population._summarize_measured(after)
