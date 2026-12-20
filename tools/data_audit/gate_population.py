"""Recompute published source-minute supply before writing any raw package.

The codec validates the entire registered minute axis. This cross-check applies
the release eligibility rules to that axis, without replaying preprocessing or
estimating any scores. Matching aggregate counts cannot establish authenticity,
per-record identity, physical capture coverage or approval to train.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict

from traffic_anomaly import release_inputs, release_minute_contract as codec
from traffic_anomaly._release_minutes import LABEL_KINDS, POLICIES, ReleaseMinuteResult, ReleaseSegment

from . import c17_g13u, gate_profile, gate_supply

_MISMATCH = 'GATE_POPULATION_MISMATCH'
_UNRESOLVED_FIELDS = ('id', 'role', 'calendar_minutes', 'record_count', 'eligible_record_count',
                      'occupied_minutes', 'eligible_occupied_minutes', 'occupied_intervals',
                      'count_histogram', 'eligible_count_histogram')


def _require(condition):
    if not condition:
        raise ValueError(_MISMATCH)


def _channels(minutes, segment, indices):
    ledger = {}
    for i in indices:
        bucket = minutes.bucket_counts[i]
        ledger[i] = dict(raw=bucket.raw_records, n=bucket.eligible_records,
            raw_channels=dict(bucket.raw_protocol_counts),
            eligible_channels=dict(bucket.eligible_protocol_counts))
    channels = dict(id=segment.id, role=segment.role, **c17_g13u._channel_summary(ledger))
    # Include empty and tainted buckets. A rejected minute may contain both
    # eligible and excluded rows, even though its feature vector is absent.
    raw = [ledger[i]['raw_channels']['unresolved'] for i in indices]
    eligible = [ledger[i]['eligible_channels']['unresolved'] for i in indices]
    occupied = [i for i in indices if ledger[i]['raw_channels']['unresolved']]
    unresolved = dict(id=segment.id, role=segment.role, calendar_minutes=len(indices),
        record_count=sum(raw), eligible_record_count=sum(eligible), occupied_minutes=len(occupied),
        eligible_occupied_minutes=sum(n > 0 for n in eligible), occupied_intervals=_intervals(minutes, occupied),
        count_histogram=dict(Counter(map(str, raw))), eligible_count_histogram=dict(Counter(map(str, eligible))))
    return channels, unresolved


def _intervals(minutes, indices):
    return c17_g13u.payload._clock_intervals([minutes.timestamps[i] for i in indices])


def _policy(minutes, groups, histories, column):
    labels = [row[column] for row in minutes.label_kinds]
    buckets = minutes.bucket_counts

    def counts(indices):
        return {kind: sum(labels[i] == kind for i in indices) for kind in LABEL_KINDS}

    def present(i):
        return buckets[i].definite_attack_present or buckets[i].label_kind_counts[column][1] > 0

    def unresolved(indices):
        return sum(minutes.values[i][8] > 0 for i in indices)

    normal = histories(tuple(label == 'normal' for label in labels))
    reports, train, test = [], [], []
    for segment, indices, selected in groups:
        valid = [i for i in indices if minutes.source_valid[i]]
        history = {str(h): dict(input_valid=len(mask), normal_eligible=sum(normal[h][i] for i in mask),
                                current_label_counts=counts(mask)) for h, mask in selected.items()}
        common = selected[30]
        full = [i for i in common if normal[30][i]]
        current = [i for i in common if labels[i] == 'normal']
        excluded = [i for i in common if labels[i] == 'unknown' and present(i)]
        if segment.role == 'train':
            train.extend(buckets[i].eligible_records for i in full)
        if segment.role == 'test':
            test.extend(current)
        reports.append(dict(id=segment.id, role=segment.role, calendar_minutes=len(indices),
            input_valid=len(valid), invalid_minutes=len(indices) - len(valid), **counts(indices),
            valid_intervals=_intervals(minutes, valid), history=history,
            common_input_valid=len(common), common_normal=len(full), common_label_counts=counts(common),
            common_attack_present=sum(present(i) for i in common),
            common_attack_excluded_unknown=len(excluded),
            common_attack_excluded_by_attempted=sum(
                column == 0 and buckets[i].definite_attack_present
                and buckets[i].label_kind_counts[0][2] > 0
                and buckets[i].label_kind_counts[1][2] == 0 for i in excluded),
            eligible_normal_supply=len(current if segment.role == 'test' else full)))
    _require(train)
    threshold = c17_g13u._quantile(sorted(train), .9)
    high = [i for i in test if buckets[i].eligible_records > threshold]
    overlap = unresolved(high)
    all_unresolved = unresolved(test)
    return dict(segments=reports, high_completion=dict(training_eligible=len(train),
        threshold=threshold, test_normal=len(test), test_high_normal=len(high),
        test_ordinary_normal=len(test) - len(high), high_intervals=_intervals(minutes, high),
        unresolved_overlap=dict(test_common_current_normal_with_unresolved=all_unresolved,
            test_high_normal_with_unresolved=overlap,
            test_ordinary_normal_with_unresolved=all_unresolved - overlap)))


def _measure(minutes, segments):
    """Internal numerical projection of a codec-validated, complete minute axis."""
    times, ordinals, _ = release_inputs._axis(segments)
    _require(times == minutes.timestamps and POLICIES == c17_g13u.POLICIES)

    def histories(mask):
        return {h: release_inputs._eligible(times, ordinals, minutes.source_valid, mask, h) for h in (15, 30)}

    valid = histories((True,) * len(times))
    groups, channels, unresolved = [], [], []
    for j, segment in enumerate(segments):
        indices = [i for i, owner in enumerate(ordinals) if owner == j]
        selected = {h: [i for i in indices if mask[i]] for h, mask in valid.items()}
        groups.append((segment, indices, selected))
        totals, trajectory = _channels(minutes, segment, indices)
        channels.append(totals)
        unresolved.append(trajectory)
    return dict(record_channels=dict(segments=channels), unresolved=dict(segments=unresolved), policies={
        name: _policy(minutes, groups, histories, column) for column, name in enumerate(POLICIES)})


def _compare(measured, source):
    # The minute package retains all assigned label counts, while the earlier
    # audit counted eligible labels in a tainted bucket. Reconstruct only the
    # endpoint fields defined above. Never infer raw words or discarded rows.
    _require(codec._same(measured['record_channels'], source['record_channels']))
    # The published intervals locate raw protocol-0 occupancy only. The
    # all-source calendar includes minutes outside these registered segments.
    _require(type(source.get('unresolved')) is dict)
    rows = source['unresolved'].get('segments')
    channels = measured['record_channels']['segments']
    _require(type(rows) is list and len(rows) == len(channels))
    expected = []
    for row, totals in zip(rows, channels, strict=True):
        _require(type(row) is dict and row.keys() >= set(_UNRESOLVED_FIELDS))
        _require((row['id'], row['role']) == (totals['id'], totals['role'])
                 and row['record_count'] == totals['raw_protocol_channels']['unresolved']
                 and row['eligible_record_count'] == totals['eligible_protocol_channels']['unresolved'])
        expected.append({key: row[key] for key in _UNRESOLVED_FIELDS})
    _require(codec._same(measured.get('unresolved'), dict(segments=expected)))
    for name in POLICIES:
        actual, expected = measured['policies'][name], source['policies'][name]
        for row, reference in zip(actual['segments'], expected['segments'], strict=True):
            _require(codec._same(row, {key: reference[key] for key in row}))
        high = actual['high_completion']
        _require(codec._same(high, {key: expected['high_completion'][key] for key in high}))


def validation_full_history_normal(pair):
    """Pilot supply on paired, replayed inputs. The v1 validation labels stay current-only."""
    minutes, labels = pair.prepared_minutes, pair.labels.saved
    result = {}
    for column, policy in enumerate(labels.policies):
        normal = tuple(row[column] == 'normal' for row in labels.label_kinds)
        whole = release_inputs._eligible(minutes.timestamps, minutes.segment_ordinals,
                                         minutes.prepared_valid, normal, 30)
        result[policy] = sum(current and complete and role == 'validation'
                             for current, complete, role in zip(minutes.common_valid, whole, pair.roles, strict=True))
    return result


def _summarize_measured(observed):
    summary = {}
    for name, report in observed['policies'].items():
        segments, high = report['segments'], report['high_completion']
        development = {role + '_normal': sum(s['eligible_normal_supply'] for s in segments if s['role'] == role)
                       for role in ('train', 'validation', 'calibration')}
        for role in ('validation', 'test'):
            parts = [s for s in segments if s['role'] == role]
            development[role + '_common'] = sum(s['common_input_valid'] for s in parts)
            development[role + '_labels'] = {k: sum(s['common_label_counts'][k] for s in parts) for k in LABEL_KINDS}
        summary[name] = dict(**development, threshold=high['threshold'], test_high_normal=high['test_high_normal'],
            test_ordinary_normal=high['test_ordinary_normal'])
    return summary


def _summary(audit):
    supply = gate_supply._summarize(audit)
    summary = {}
    for name, policy in supply['policies'].items():
        stages, high = policy['stages'], policy['high']
        summary[name] = dict(train_normal=stages['train']['eligible_normal'],
            validation_normal=stages['validation']['eligible_normal'],
            validation_common=stages['validation']['common'],
            validation_labels={k: stages['validation'][k] for k in LABEL_KINDS},
            calibration_normal=stages['calibration']['eligible_normal'],
            test_common=stages['test']['common'], test_labels={k: stages['test'][k] for k in LABEL_KINDS},
            threshold=high['threshold'], test_high_normal=high['minutes'],
            test_ordinary_normal=high['ordinary_minutes'])
    return summary


def verify_population(minutes: ReleaseMinuteResult, segments: tuple[ReleaseSegment, ...]) -> dict:
    """Require a sealed raw result matching the pinned five-source, seven-segment audit."""
    try:
        decoded = codec.decode_release_minute_package(dict(codec.encode_release_minute_package(minutes, segments)))
        profile, evidence = gate_profile.report_and_evidence()
        gate_profile.require_reviewed(profile)
        audit = evidence[2]
        digest = profile['evidence_lf_sha256']['2026-10-24-c17-g13u-audit.json']
        _require(digest == gate_supply._DIGEST)
        _require(profile['gate'] == 'BLOCKED' and profile['execution_permitted'] is False
                 and profile['model_common_valid_minutes'] is None)
        _require(decoded.minutes.source_bytes == tuple(row['bytes'] for row in profile['resources'])
                 and decoded.minutes.source_sha256 == tuple(row['sha256'] for row in profile['resources'])
                 and decoded.minutes.raw_records == profile['source_rows'])
        for actual, ref in zip(decoded.segments, profile['segments'], strict=True):
            _require((actual.id, actual.role, actual.start.isoformat(), actual.end.isoformat()) ==
                     (ref['id'], ref['role'], ref['start'], ref['end']))
        measured = _measure(decoded.minutes, decoded.segments)
        _compare(measured, audit['actual_result'])
        summary = _summarize_measured(measured)
        _require(codec._same(summary, _summary(audit)))
        return dict(schema='G13U_MINUTE_POPULATION_CHECK_V1', status='MATCHED',
            scope='PUBLISHED_AGGREGATES_ONLY', raw_identity=asdict(decoded.identity),
            profile_sha256=profile['profile_sha256'], audit_sha256=digest,
            gate='BLOCKED', execution_permitted=False, model_common_valid_minutes=None,
            policies=summary)
    except Exception:
        raise ValueError(_MISMATCH) from None
