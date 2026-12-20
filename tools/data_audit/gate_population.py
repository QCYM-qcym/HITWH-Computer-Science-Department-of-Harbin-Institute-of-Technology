"""Recompute published source-minute supply before writing any raw package.

The codec validates the entire registered minute axis. This cross-check applies
the release eligibility rules to that axis, without replaying preprocessing or
estimating any scores. Matching aggregate counts cannot establish authenticity,
per-record identity, physical capture coverage or approval to train.
"""
from __future__ import annotations

from dataclasses import asdict

from traffic_anomaly import _release_csv as csv, release_inputs, release_minute_contract as codec
from traffic_anomaly._release_minutes import LABEL_KINDS, POLICIES, ReleaseMinuteResult, ReleaseSegment

from . import (c17_g13u, gate_population_cross, gate_population_mixed,
               gate_population_zero, gate_profile, gate_receipts, gate_supply, gate_zero)

_MISMATCH = 'GATE_POPULATION_MISMATCH'
_UNRESOLVED_FIELDS = ('id', 'role', 'calendar_minutes', 'record_count', 'eligible_record_count',
                      'occupied_minutes', 'eligible_occupied_minutes', 'occupied_intervals',
                      'count_histogram', 'eligible_count_histogram', 'occupied_bucket_gap_minutes',
                      'longest_occupied_run_minutes', 'original_source_clock_hour_counts',
                      'original_source_clock_day_counts', 'unresolved_record_fraction',
                      'eligible_unresolved_record_fraction', 'descriptive_lags')


def _require(condition):
    if not condition:
        raise ValueError(_MISMATCH)


def _channels(minutes, segment, indices):
    ledger = {}
    for i in indices:
        bucket = minutes.bucket_counts[i]
        ledger[minutes.timestamps[i]] = dict(raw=bucket.raw_records, n=bucket.eligible_records,
            raw_channels=dict(bucket.raw_protocol_counts),
            eligible_channels=dict(bucket.eligible_protocol_counts))
    channels = dict(id=segment.id, role=segment.role, **c17_g13u._channel_summary(ledger))
    # Include tainted and empty buckets on the full segment clock. Only
    # the whitelisted diagnostics follow from these two sets of marginals.
    # The package does not reveal the original labels of protocol-0 rows.
    counts = c17_g13u._unresolved_accumulator()
    counts.update(record_count=channels['raw_protocol_channels']['unresolved'],
                  eligible_record_count=channels['eligible_protocol_channels']['unresolved'])
    diagnostic = dict(id=segment.id, role=segment.role, **c17_g13u._diagnostic(counts, ledger))
    return channels, {key: diagnostic[key] for key in _UNRESOLVED_FIELDS}


def _intervals(minutes, indices):
    return c17_g13u.payload._clock_intervals([minutes.timestamps[i] for i in indices])


def _record_labels(minutes, segment, indices):
    # Row counts precede validity and minute-label reduction. Even a wholly
    # excluded bucket may carry source labels that belong to this segment.
    counts = tuple(tuple(sum(minutes.bucket_counts[i].label_kind_counts[p][k] for i in indices)
                         for k in range(len(LABEL_KINDS))) for p in range(len(POLICIES)))
    return dict(id=segment.id, role=segment.role, label_kind_counts=counts)


def _expected_record_labels(source, channels):
    # This release has no label anomalies. The two published marginals
    # identify three record classes, not individual label/category pairs.
    def marginal(values, vocabulary, total):
        _require(type(values) is dict and values and all(
            type(key) is str and key in vocabulary and type(n) is int and n > 0 for key, n in values.items()))
        _require(sum(values.values()) == total)
        return values

    expected = []
    policies = source.get('policies')
    _require(type(policies) is dict and policies.keys() == set(POLICIES)
             and all(type(p) is dict and type(p.get('segments')) is list
                     and len(p['segments']) == len(channels) for p in policies.values()))
    axes = [policies[policy]['segments'] for policy in POLICIES]
    for totals, *rows in zip(channels, *axes, strict=True):
        _require(all(type(row) is dict for row in rows))
        total = totals['raw_completed_records']
        labels = marginal(rows[0].get('source_labels'),
                          csv._NORMAL_LABELS + csv._ATTACK_LABELS + csv._ATTEMPTED_LABELS, total)
        categories = marginal(rows[0].get('source_attempted_categories'),
                              csv._EMPTY_CATEGORIES + csv._ATTEMPTED_CATEGORIES, total)
        for row in rows:
            _require(codec._same(row.get('source_labels'), labels)
                     and codec._same(row.get('source_attempted_categories'), categories)
                     and codec._same(row.get('raw_completed_records'), total)
                     and (row.get('id'), row.get('role')) == (totals['id'], totals['role']))
        normal, attack, attempted = (sum(labels.get(label, 0) for label in group)
            for group in (csv._NORMAL_LABELS, csv._ATTACK_LABELS, csv._ATTEMPTED_LABELS))
        _require(attempted == sum(categories.get(k, 0) for k in csv._ATTEMPTED_CATEGORIES))
        counts = ((normal, attack, attempted), (normal + attempted, attack, 0), (normal, attack + attempted, 0))
        expected.append(dict(id=totals['id'], role=totals['role'], label_kind_counts=counts))
    return dict(segments=expected)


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
    groups, channels, unresolved, labels = [], [], [], []
    for j, segment in enumerate(segments):
        indices = [i for i, owner in enumerate(ordinals) if owner == j]
        selected = {h: [i for i in indices if mask[i]] for h, mask in valid.items()}
        groups.append((segment, indices, selected))
        totals, trajectory = _channels(minutes, segment, indices)
        channels.append(totals)
        unresolved.append(trajectory)
        labels.append(_record_labels(minutes, segment, indices))
    issues = {s.id: {} for s in segments}
    for t, key, b in zip(times, minutes.segment_ids, minutes.bucket_counts, strict=True):
        if b.unused_field_issue_records:
            issues[key][t] = (b.unused_field_issue_records, b.eligible_records, b.excluded_records)
    return dict(record_channels=dict(segments=channels), record_labels=dict(segments=labels), issues=issues,
                unresolved=dict(segments=unresolved), policies={
        name: _policy(minutes, groups, histories, column) for column, name in enumerate(POLICIES)})


def _compare_issues(measured, source):
    # In a tainted bucket raw flags only bound the eligible count. Accept
    # this projection only when the lower bounds (including the reported
    # occupied minutes) account for the entire historical eligible total.
    impact = source.get('all_column_filter_impact')
    _require(type(impact) is dict and type(impact.get('affected_intervals')) is list)
    affected = gate_supply._minutes(impact['affected_intervals'])
    issues = measured.get('issues')
    _require(type(issues) is dict and issues.keys() == {s['id'] for s in measured['record_channels']['segments']})
    ledger = {}
    for buckets in issues.values():
        for t, (raw, n, excluded) in buckets.items():
            _require(all(type(v) is int and v >= 0 for v in (raw, n, excluded)) and 0 < raw <= n + excluded)
            flagged = max(raw - excluded, int(t in affected))
            _require(t not in ledger and flagged <= min(raw, n))
            ledger[t] = dict(n=n, other_field_issues=flagged)
    _require(codec._same(impact, c17_g13u.payload._filter_impact(ledger, ledger)))
    for policy in POLICIES:
        for row in source['policies'][policy]['segments']:
            expected = c17_g13u.payload._filter_impact(ledger, issues[row['id']])
            _require(codec._same(row.get('all_column_filter_impact'), expected))


def _compare(measured, source):
    # Compare the assigned source-label marginals separately from the
    # historical policy endpoints, which use eligible labels in tainted buckets.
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
    _require(codec._same(measured.get('record_labels'), _expected_record_labels(source, channels)))
    _compare_issues(measured, source)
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


def _check_rate_evidence(minutes, evidence):
    # Only the pinned five-file proof identifies all raw issues as eligible
    # and located in five distinct valid buckets. No general raw=eligible rule.
    from . import gate_rate_evidence

    stamps = gate_rate_evidence.validate(evidence[0], evidence[1], evidence[2]['actual_result'])
    observed = tuple((t, b.unused_field_issue_records, valid)
                     for t, b, valid in zip(minutes.timestamps, minutes.bucket_counts, minutes.source_valid, strict=True)
                     if b.unused_field_issue_records)
    _require(type(stamps) is tuple and len(stamps) == len(set(stamps)) == 5
             and codec._same(observed, tuple((t, 1, True) for t in stamps)))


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
        gate_receipts._verify_axis(decoded, gate_receipts._expected(profile, evidence))
        _check_rate_evidence(decoded.minutes, evidence)
        measured = _measure(decoded.minutes, decoded.segments)
        _compare(measured, audit['actual_result'])
        # Marginals cannot detect a change in eligible co-occurrence or a
        # label swap between occupied and unoccupied warm-up minutes.
        gate_population_mixed.verify(decoded.minutes, decoded.segments, audit['actual_result'])
        gate_population_cross.verify(decoded.minutes, decoded.segments, profile['profile_sha256'])
        # Only these two published audits justify the stronger per-bucket
        # constraints. Do not generalize them to arbitrary raw packages.
        gate_zero.conditions(evidence)
        gate_population_zero.verify(decoded.minutes, decoded.segments, evidence)
        summary = _summarize_measured(measured)
        _require(codec._same(summary, _summary(audit)))
        return dict(schema='G13U_MINUTE_POPULATION_CHECK_V1', status='MATCHED',
            scope='PUBLISHED_AGGREGATES_ONLY', raw_identity=asdict(decoded.identity),
            profile_sha256=profile['profile_sha256'], audit_sha256=digest,
            gate='BLOCKED', execution_permitted=False, model_common_valid_minutes=None,
            policies=summary)
    except Exception:
        raise ValueError(_MISMATCH) from None
