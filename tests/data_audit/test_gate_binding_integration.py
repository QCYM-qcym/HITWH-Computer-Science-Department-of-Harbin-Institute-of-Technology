"""SYNTHETIC_ONLY. Exercise disk → raw → prepared, never an estimator or source profile grant.

The inner replay can match invented input. The outer check must reject that
same input before attempting any derivation, regardless of its consistency.
"""
from dataclasses import asdict, replace
from datetime import timedelta
from hashlib import sha256
import json
from pathlib import Path

import pytest

from tests.core import test_release_seven_segment_bridge as bridge
from tests.core.release_input_cases import documents, reseal
from tests.core.test_release_disk import HEADER, encoded, row
from tools.data_audit import gate_binding, gate_population, gate_profile, gate_receipts
from traffic_anomaly import release_inputs as inputs
from traffic_anomaly._release_file_reader import ReleaseFileReceipt
from traffic_anomaly.release_minute_contract import (
    decode_release_minute_package, encode_release_minute_package,
)
from traffic_anomaly.release_model_inputs import pair_release_model_inputs


def _chain(directory, attempted, *, before_write=None, **options):
    # Recover the actual receipt from the same single pass used by the existing
    # five-CSV fixture. Its raw and prepared packages both round-trip on disk.
    execute = bridge.execute
    results = []

    def record(folder, populations, segments, **kwargs):
        if before_write is not None:
            before_write(populations, segments)
        result = execute(folder, populations, segments, **kwargs)
        results.append((result, segments))
        return result

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(bridge, 'execute', record)
        raw, saved, _ = bridge._reload(directory, attempted=attempted, **options)
    (disk, segments), = results
    assert disk.resources.reader_receipts.source_content_open_count == 5
    assert disk.minutes == raw.minutes and disk.minutes is not raw.minutes
    assert segments == raw.segments and segments is not raw.segments
    return disk, segments, raw, saved


@pytest.fixture(scope='module')
def plain(tmp_path_factory):
    return _chain(tmp_path_factory.mktemp('plain'), False)


@pytest.fixture(scope='module')
def mixed(tmp_path_factory):
    return _chain(tmp_path_factory.mktemp('attempted'), True)


def _reject(*args):
    with pytest.raises(ValueError, match='^DERIVATION_MISMATCH$') as caught:
        gate_binding.verify_derivation(*args)
    assert caught.value.args == ('DERIVATION_MISMATCH',)
    assert caught.value.__context__ is None or caught.value.__suppress_context__


def _forbidden(*args, **kwargs):
    pytest.fail('unexpected operation at the audit boundary')


def test_replay_confirms_only_internal_correspondence(mixed, monkeypatch):
    _, _, raw, saved = mixed
    calls = []

    def replay(*args):
        calls.append('replay')
        return inputs.verify_release_input_derivation(*args)

    def pair(*args):
        calls.append('pair')
        return pair_release_model_inputs(*args)

    with monkeypatch.context() as patch:
        patch.setattr(gate_binding, 'verify_release_input_derivation', replay)
        patch.setattr(gate_binding, 'pair_release_model_inputs', pair)
        patch.setattr(inputs, '_fit_state', _forbidden)
        patch.setattr(inputs, '_fit_statistics', _forbidden)
        patch.setattr(gate_profile, 'read_evidence', _forbidden)
        patch.setattr(Path, 'open', _forbidden)
        result = gate_binding.verify_derivation(*mixed)
    assert calls == ['replay', 'pair']
    assert result['raw_identity'] == asdict(raw.identity)
    assert result['prepared_identity'] == asdict(saved.identity)
    assert result['configuration_sha256'] == saved.context.configuration_sha256
    assert result['gate'] == 'BLOCKED' and result['execution_permitted'] is False
    assert result['scope'] == 'SAVED_PARAMETER_DERIVATION_ONLY'
    assert result['registered_source_check'] == 'NOT_PERFORMED'
    assert result['source_authentication'] == 'NOT_AUTHENTICATED'
    assert result['replay_status'] == 'MATCHED' and result['fit_parameters'] == 'NOT_REESTIMATED'
    # Six 40-minute spans, plus an 8-minute and a 31-minute run around the gap.
    assert result['input_common_minutes'] == 6 * (40 - 30) + (31 - 30)
    assert result['preprocessing_count'] == result['training_count'] == result['calibration_count'] == 10
    assert result['model_common_valid_minutes'] is None
    assert result['operations'] == dict.fromkeys(
        ('preprocessing', 'real_training', 'scoring', 'score_calibration'), 'NOT_RUN')
    text = json.dumps(result, allow_nan=False)
    for private in ('invented-', 'current_values', 'residual', 'source_sha256', 'label_kinds'):
        assert private not in text


@pytest.mark.parametrize('options,common,calibration', [
    ({'extra_gaps': True}, 54, 10),  # loss of one validation endpoint and six test endpoints
    ({'missing_role': 'calibration'}, 51, 0),  # neither remaining run can warm up H30
])
def test_replay_never_grants_admission(tmp_path, options, common, calibration):
    chain = _chain(tmp_path, True, **options)
    report = gate_binding.verify_derivation(*chain)
    assert report['replay_status'] == 'MATCHED'
    assert report['input_common_minutes'] == common
    assert report['calibration_count'] == calibration
    assert report['gate'] == 'BLOCKED' and report['execution_permitted'] is False
    assert report['model_common_valid_minutes'] is None


def test_three_internal_checks_agree_on_one_invented_release(tmp_path):
    files = []

    def include_exclusions(populations, segments):
        # Complete one record in validation from the preceding train minute.
        # Another starts on the first day just outside the three registered spans.
        boundary = segments[1].start - timedelta(microseconds=1)
        for stamp, duration in ((boundary, '1'), (segments[2].end, '0')):
            populations[0].append(row(
                20000 + int(duration), Timestamp=stamp.strftime('%Y-%m-%d %H:%M:%S.%f'),
                Protocol='6', Label='BENIGN', **{'Flow Duration': duration, 'Attempted Category': '-1'}))
        for i, rows in enumerate(populations):
            payload = encoded(rows)
            files.append(ReleaseFileReceipt(i, len(payload), sha256(payload).hexdigest(), len(rows)))

    chain = _chain(tmp_path, True, before_write=include_exclusions)
    disk, segments, raw, _ = chain
    assert [r.logical_rows for r in files] == [122, 40, 39, 40, 41]
    invented = dict(scope='SYNTHETIC_ONLY', files=[asdict(r) for r in files],
                    segments=[asdict(s) for s in segments])
    digest = sha256(json.dumps(invented, sort_keys=True, default=str).encode()).hexdigest()
    # 280 slots, one empty, one with two records, plus two excluded records.
    # The one cross-boundary exclusion invalidates an otherwise occupied slot.
    expected = gate_receipts._Expected(
        profile_sha256=digest, files=tuple(files), segments=segments,
        calendar_minutes=280, valid_minutes=278, eligible_records=280, excluded_records=2,
        outside_records=1, cross_partition_records=1,
        raw_channels=dict(tcp=274, udp=0, known_other=0, unresolved=8, excluded_protocol=0),
        eligible_channels=dict(tcp=272, udp=0, known_other=0, unresolved=8),
        row_classes=dict(normal=277, attack=1, attempted=4))
    receipts = gate_receipts._verify_receipts(disk, segments, expected)
    decoded = decode_release_minute_package(dict(encode_release_minute_package(disk.minutes, segments)))
    measured = gate_population._measure(decoded.minutes, decoded.segments)
    policies = gate_population._summarize_measured(measured)
    replay = gate_binding.verify_derivation(*chain)
    assert receipts['raw_identity'] == asdict(decoded.identity) == asdict(raw.identity)
    assert receipts['raw_identity'] == replay['raw_identity']
    assert receipts['profile_sha256'] != gate_profile.REVIEWED_PROFILE_SHA256
    assert receipts['execution_permitted'] is replay['execution_permitted'] is False
    gate_binding._compare_counts(policies, replay['qualifications'], replay['validation_full_history_normal'])
    assert replay['input_common_minutes'] == 10 + 9 + 10 + 31
    assert policies['P_U']['test_labels'] == dict(normal=28, attack=0, unknown=3)
    assert all(p['threshold'] == 1 and p['test_high_normal'] == 0 for p in policies.values())


@pytest.mark.parametrize('offset,normal,full', [(15, 10, 0), (30, 9, 0), (39, 9, 9)])
def test_validation_current_and_full_history_survive_disk_round_trip(tmp_path, offset, normal, full):
    def relabel(populations, segments):
        target = populations[0][40 + offset]
        assert target[HEADER.index('id')] == str(40 + offset)
        target[HEADER.index('Label')] = 'Botnet - Attempted'
        target[HEADER.index('Attempted Category')] = '0'

    chain = _chain(tmp_path, True, before_write=relabel)
    disk, segments, raw, saved = chain
    policies = gate_population._summarize_measured(gate_population._measure(disk.minutes, segments))
    replay = gate_binding.verify_derivation(*chain)
    from tools.data_audit.gate_contrasts import review_ae_contrasts
    review = review_ae_contrasts(raw, saved)
    counts = replay['qualifications']
    assert counts == review['qualification_counts']
    assert counts['P_U']['validation_current_normal'] == normal
    assert counts['P_U']['validation_current_unknown'] == counts['P_A']['validation_current_attack'] == 10 - normal
    assert all(p['validation_common'] == 10 for p in policies.values())
    expected = dict(P_U=full, P_B=10, P_A=full)
    assert replay['validation_full_history_normal'] == review['validation_full_history_normal'] == expected
    assert review['missing_supply'] == ([] if full else ['validation_normal']) + ['test_attack']
    gate_binding._compare_counts(policies, counts, expected)
    for changed in (dict(expected, P_U=full + 1), dict(expected, P_B=10.), dict(P_U=full), dict(expected, P_U=False)):
        with pytest.raises(ValueError):
            gate_binding._compare_counts(policies, counts, changed)
    for edited in (dict(validation_common=10.), dict(validation_common=9),
                   dict(validation_labels=dict(normal=normal, attack=0, unknown=False))):
        with pytest.raises(ValueError):
            gate_binding._compare_counts(dict(policies, P_U=dict(policies['P_U'], **edited)), counts, expected)
    assert replay['execution_permitted'] is review['execution_permitted'] is False


def test_consistent_artificial_files_fail_before_replay(mixed, monkeypatch, capsys):
    # Record the actual refusal, rather than counting any exception as evidence.
    observed = []
    verify = gate_binding.gate_receipts.verify_receipts

    def check_source(disk, segments):
        try:
            return verify(disk, segments)
        except ValueError as exc:
            observed.append((disk, segments, str(exc)))
            raise

    monkeypatch.setattr(gate_binding.gate_receipts, 'verify_receipts', check_source)
    monkeypatch.setattr(gate_binding.gate_population, 'verify_population', _forbidden)
    monkeypatch.setattr(gate_binding, 'verify_derivation', _forbidden)
    with pytest.raises(ValueError, match='^GATE_BINDING_MISMATCH$') as caught:
        gate_binding.verify_chain(*mixed)
    assert caught.value.__context__ is None or caught.value.__suppress_context__
    assert observed == [(*mixed[:2], 'RECEIPT_MISMATCH')]
    assert capsys.readouterr() == ('', '')


@pytest.mark.parametrize('change', ['substitute', 'boolean', 'float', 'extra_kind'])
def test_policy_counts_survive_replay_without_redistributing_unknowns(mixed, change):
    # Three of four Attempted endpoints survive H30. One of these also
    # contains a definite attack. The other 28 eligible minutes are normal.
    expected = {
        'P_U': {'normal': 28, 'attack': 0, 'unknown': 3},
        'P_B': {'normal': 30, 'attack': 1, 'unknown': 0},
        'P_A': {'normal': 28, 'attack': 3, 'unknown': 0},
    }
    policies = {key: dict(train_normal=10, calibration_normal=10, validation_normal=10,
                          validation_common=10, validation_labels=dict(normal=10, attack=0, unknown=0),
                          test_labels=kinds, test_common=31) for key, kinds in expected.items()}
    replay = gate_binding.verify_derivation(*mixed)
    qualifications = replay['qualifications']
    full = replay['validation_full_history_normal']
    gate_binding._compare_counts(policies, qualifications, full)
    # Keep both the total and the normal denominator numerically unchanged.
    edited = policies['P_U']
    if change == 'substitute':
        edited['test_labels'] = dict(normal=28, attack=3, unknown=0)
    elif change == 'boolean':
        edited['test_labels']['attack'] = False
    elif change == 'float':
        edited['test_common'] = 31.0
    else:
        edited['test_labels']['extra'] = 0
    with pytest.raises(ValueError):
        gate_binding._compare_counts(policies, qualifications, full)


def test_label_only_change_cannot_cross_any_edge(plain, mixed):
    disk, segments, raw, saved = plain
    other, same_axis, altered_raw, altered_saved = mixed
    assert segments == same_axis and raw.minutes.values == altered_raw.minutes.values
    assert saved.minutes == altered_saved.minutes and saved.labels != altered_saved.labels
    assert raw.identity != altered_raw.identity and saved.identity != altered_saved.identity
    # The two packages in the first case are a valid pair, but not for this disk.
    _reject(other, segments, raw, saved)
    _reject(disk, segments, altered_raw, saved)
    _reject(disk, segments, raw, altered_saved)


def test_changed_registration_with_same_minute_count_is_rejected(mixed):
    disk, segments, raw, saved = mixed
    changed = (*segments[:-1], replace(segments[-1], id='private-segment'))
    _reject(disk, changed, raw, saved)


def test_stale_or_unbound_package_identifiers_are_rejected(mixed):
    disk, segments, raw, saved = mixed
    stale = replace(raw.identity, manifest_sha256='a' * 64)
    _reject(disk, segments, replace(raw, identity=stale), saved)
    # Make both saved-package identity copies agree while the bytes disagree.
    altered = replace(saved.identity, manifest_byte_count=saved.identity.manifest_byte_count + 1)
    forged = replace(saved, identity=altered, load_report=replace(saved.load_report, identity=altered))
    assert pair_release_model_inputs(raw, forged).prepared_identity == altered
    _reject(disk, segments, raw, forged)


@pytest.mark.parametrize('index', range(4), ids=['disk', 'segments', 'raw', 'prepared'])
def test_malformed_arguments_have_no_private_echo(mixed, index, capsys):
    args = list(mixed)
    args[index] = 'private-input'
    _reject(*args)
    assert capsys.readouterr() == ('', '')


@pytest.mark.parametrize('field', ['swapped_values', 'source_order', 'bool_as_int', 'negative_zero'])
def test_disk_binding_requires_canonical_payload(mixed, field):
    disk, segments, raw, saved = mixed
    m = disk.minutes
    if field == 'swapped_values':
        # Same source receipts, timestamps, column counts and label counts.
        changed = replace(m, values=(m.values[1], m.values[0], *m.values[2:]))
        assert m.values[0] != m.values[1]
    elif field == 'source_order':
        changed = replace(m, source_sha256=m.source_sha256[::-1], source_bytes=m.source_bytes[::-1])
    elif field == 'bool_as_int':
        changed = replace(m, source_valid=(1, *m.source_valid[1:]))
        assert changed == m
    else:
        row = m.values[0]
        assert row[8] == 0.0
        changed = replace(m, values=((*row[:8], -0.0, *row[9:]), *m.values[1:]))
        assert changed == m
    _reject(replace(disk, minutes=changed), segments, raw, saved)


@pytest.mark.parametrize('field', ['current', 'h15', 'h30', 'mean', 'fit_rows'])
def test_resealed_but_not_replayable_package_passes_pairing_alone(mixed, field):
    disk, segments, raw, saved = mixed
    docs = documents(dict(inputs.encode_release_input_package(saved)))
    if field == 'current':
        docs['inputs.json']['current_values'][35][1] += 1.0
    elif field in ('h15', 'h30'):
        docs['inputs.json']['histories'][field[1:]]['residual'][35][1] += 1.0
    elif field == 'mean':
        docs['preprocess.json']['state']['mean'][1] += 1.0
    else:
        docs['preprocess.json']['state']['fit_rows_sha256'] = 'b' * 64
    changed = inputs.decode_release_input_package(reseal(docs))
    assert changed.identity != saved.identity and changed.context == saved.context
    assert pair_release_model_inputs(raw, changed).prepared_identity == changed.identity
    _reject(disk, segments, raw, changed)
