"""Reconcile historical G12, time-only registration and G13U on the same clock.

No paths or execution options. Only the pinned, already published summaries
are used. This does not authenticate any original release or certify coverage.
"""
from __future__ import annotations

from datetime import datetime
import json
import sys

from traffic_anomaly.release_minute_contract import _same

from . import c17_improved as rules, gate_days, gate_profile, gate_supply
from .c17_g13u import POLICIES

REVIEWED_SHA256 = 'd06acc76ce7d695b7b775aad0bc07a97394b43897e4619091737a1b78284d0a6'
_ERROR = 'GATE_LINEAGE_UNAVAILABLE'
_FIELDS = ('rows', 'registered', 'outside', 'cross_partition', 'eligible')


def _require(condition):
    if not condition:
        raise ValueError(_ERROR)


def _source_clock(text):
    value = rules._iso_clock_value(text)
    _require(value.tzinfo is None and value.isoformat(' ', timespec='microseconds') == text)
    return value


def _support(file, segments, monday):
    first = _source_clock(file['min_start'])
    start = rules._minute(first)
    if first != start:
        start += rules.MINUTE
    end = rules._minute(_source_clock(file['max_end_under_us']))
    n = (end - start) // rules.MINUTE
    _require(0 < n <= 1440 and _same(file['record_support_inner_full_minute_candidate'], dict(
        start=start.isoformat(' ', timespec='microseconds'), end=end.isoformat(' ', timespec='microseconds'),
        calendar_minutes=n, coverage_certification='NONE_RECORD_SUPPORT_ONLY')))
    cursor = start
    for segment, span in zip(segments, (180, 120, 180) if monday else (n,), strict=True):
        _require(datetime.fromisoformat(segment['start']) == cursor)
        cursor += span * rules.MINUTE
        _require(datetime.fromisoformat(segment['end']) == cursor <= end)
    return (end - cursor) // rules.MINUTE


def _old_pairs(items):
    return gate_profile._pairs([dict(x, rows=x['records']) for x in items])


def _file_delta(legacy, current, zero, name, day):
    for key in ('file_id', 'protocol_counts', 'rows', 'in_candidate_ranges', 'label_category_counts'):
        _require(_same(legacy[key], current[key]))
    unresolved = current['unresolved']
    count = unresolved['eligible_record_count']
    _require(zero['file'] == name and zero['protocol0_rows'] == current['protocol_counts']['0'])
    _require(_same(legacy['flow_reasons'], dict(current['flow_reasons'],
                                               invalid_unsupported_protocol=zero['protocol0_rows'])))
    pairs = _old_pairs(zero['label_category_counts'])
    _require(pairs.total() == zero['protocol0_rows'] and all(code == '-1' for _, code in pairs))
    _require(_same({word: n for (word, _), n in pairs.items()}, unresolved['original_labels']))
    _require(_same(unresolved['original_attempted_categories'], {'-1': pairs.total()}))
    _require(type(legacy['eligible_completed_records']) is int
             and legacy['eligible_completed_records'] + count == day['eligible'])
    return count


def _intervals(spec, timing, valid):
    # Compare the actual missing positions, not just how many were missing.
    start = datetime.fromisoformat(spec['start'])
    calendar = {start + i * rules.MINUTE for i in range(spec['calendar_minutes'])}
    empty = timing['empty_completion_minute_keys']
    tainted = timing['boundary_tainted_minute_keys']
    _require(tainted == sorted(set(tainted)) and empty == []
             and _same(timing['empty_completion_minutes'], 0)
             and _same(timing['boundary_tainted_completion_minutes'], len(tainted))
             and _same(timing['calendar_minutes'], len(calendar))
             and _same(timing['occupied_completion_minutes'], len(calendar)))
    _require({datetime.fromisoformat(gate_profile.minute(t)) for t in tainted} == calendar - valid)
    _require(_same(timing['history_valid_upper_after_time_boundary_taint_only'],
                   {'15': spec['h15'], '30': spec['h30']}))
    return len(tainted)


def _segment_delta(spec, timing, zero, diagnostic, channels, policies):
    _require(zero['id'] == diagnostic['id'] == spec['id'] == timing['id'])
    pairs = _old_pairs(zero['label_category_counts'])
    _require(pairs == gate_profile._pairs(diagnostic['label_category_counts']))
    n = pairs.total()
    _require(all(code == '-1' for _, code in pairs))
    _require(_same({word: count for (word, _), count in pairs.items()}, diagnostic['original_labels'])
             and _same(diagnostic['original_attempted_categories'], {'-1': n})
             and _same(diagnostic['original_source_clock_day_counts'], {spec['start'][:10]: n}))
    _require(_same(zero['protocol0_rows_completing_in_range'], n)
             and _same(diagnostic['record_count'], n) and channels['raw_protocol_channels']['unresolved'] == n
             and _same(diagnostic['eligible_record_count'], channels['eligible_protocol_channels']['unresolved']))
    occupied = gate_supply._minutes(diagnostic['occupied_intervals'])
    _require(_same(diagnostic['occupied_minutes'], len(occupied))
             and _same(zero['protocol0_tainted_completion_minutes_under_existing_config'], len(occupied)))
    now = gate_supply._minutes(policies[0][1]['valid_intervals'])
    tainted = _intervals(spec, timing, now)
    before = now - occupied
    for legacy, current in policies:
        for k in ('id', 'role', 'calendar_minutes', 'raw_completed_records',
                  'source_labels', 'source_attempted_categories'):
            _require(_same(legacy[k], current[k]))
        _require(_same(legacy['flow_reasons'], dict(current['flow_reasons'], invalid_unsupported_protocol=n)))
        _require(gate_supply._minutes(legacy['valid_intervals']) == before
                 and _same(legacy['input_valid'], len(before))
                 and _same(legacy['eligible_completed_records'],
                           current['eligible_completed_records'] - diagnostic['eligible_record_count']))
        for h in (15, 30):
            _require(not gate_supply._minutes(legacy['valid_intervals'], h)
                     and _same(legacy['history'][str(h)]['input_valid'], 0))
    return dict(id=spec['id'], day=spec['start'][:10], old_valid_minutes=len(before),
                added_valid_minutes=len(now & occupied), boundary_invalid_minutes=tainted,
                added_eligible_rows=diagnostic['eligible_record_count'], common=spec['h30'])


def _report():
    profile, evidence = gate_profile.report_and_evidence()
    gate_profile.require_reviewed(profile)
    old, config, audit, _ = evidence
    supply = gate_supply._summarize(audit)
    legacy, result = old['minute_audit'], audit['actual_result']
    timing = old['time_only_label_blind_profile']
    zero = old['protocol0_investigation']['post_registration_protocol0_label_crosscheck']
    _require(timing['label_or_attempted_values_used'] is False
             and _same(timing['candidate_registration'], config['candidate_registration'])
             and profile['evidence_lf_sha256']['2026-10-24-c17-g13u-audit.json']
             == supply['source_sha256'] == gate_supply._DIGEST)
    days = gate_days.summarize(old, config, result)
    specs = profile['segments']
    _require(zero['policy_changed'] is False and zero['raw_rows_or_identity_values_exported'] is False)
    for key in ('input_rows', 'label_category_counts', 'protocol_counts'):
        _require(_same(legacy[key], result[key]))
    daily_zero = {d['day']: f['protocol_counts']['0'] for d, f in zip(days, result['files'], strict=True)}
    _require(_same(result['unresolved']['all_source']['original_source_clock_day_counts'], daily_zero))
    outside, visible, added = {}, [], 0
    for i, (day, file, past, row, prior) in enumerate(zip(
            days, timing['files'], legacy['files'], result['files'], zero['files'], strict=True)):
        group = [s for s in specs if s['start'][:10] == day['day']]
        tail = _support(file, group, i == 0)
        if i == 0:
            monday_tail = tail
        added += _file_delta(past, row, prior, file['file'], day)
        if day['outside_channels']['unresolved']:
            outside[file['file']] = day['outside_channels']['unresolved']
        common = sum(s['h30'] for s in group)
        for policy in result['policies'].values():
            ledger = policy['days'][i]
            _require(ledger['day'] == day['day'] and _same(ledger['common_input_valid'], common))
        visible.append(dict(day=day['day'], common=common, **{k: day[k] for k in _FIELDS}))
    _require(_same(outside, zero['outside_registered_candidate_rows_by_file']))
    _require(_old_pairs(zero['overall_label_category_counts']) ==
             gate_profile._pairs(result['unresolved']['all_source']['label_category_counts']))
    pairs = [zip(legacy['conditional'][p]['segments'], result['policies'][p]['segments'], strict=True)
             for p in POLICIES]
    segments = [_segment_delta(spec, clock, prior, diagnostic, channels, policies)
                for spec, clock, prior, diagnostic, channels, *policies in zip(
                    specs, timing['time_only_candidate_supply'], zero['registered_segments'],
                    result['unresolved']['segments'], result['record_channels']['segments'], *pairs, strict=True)]
    view = dict(days=visible, **{k: sum(row[k] for row in visible) for k in (*_FIELDS, 'common')})
    _require(sum(s['added_eligible_rows'] for s in segments) == added)
    reconciliation = dict(g12_eligible_rows=view['eligible'] - added, g13u_added_eligible_rows=added,
        g12_valid_minutes=sum(s['old_valid_minutes'] for s in segments),
        g13u_added_valid_minutes=sum(s['added_valid_minutes'] for s in segments),
        g13u_valid_minutes=profile['valid_minutes'],
        boundary_invalid_minutes=sum(s['boundary_invalid_minutes'] for s in segments),
        empty_minutes=0, monday_unused_full_minutes=monday_tail, g12_common_minutes=0,
        g13u_common_minutes=view['common'])
    return dict(schema='G13U_DAILY_LINEAGE_V1', scope='PUBLISHED_SOURCE_AND_SEGMENT_AGGREGATES_ONLY',
                profile_sha256=profile['profile_sha256'], supply_sha256=supply['source_sha256'],
                gate='BLOCKED', execution_permitted=False, model_common_valid_minutes=None,
                model_execution='NOT_RUN', formal_experiments=supply['formal_experiments'],
                source_authentication=profile['source_authentication'], coverage=profile['coverage'],
                days=days, segments=segments, view=view, reconciliation=reconciliation)


def load_report() -> dict:
    """Bind public counts and their meaning to the reviewed projection."""
    try:
        report = _report()
        digest = gate_profile._profile_digest(report)
        _require(digest == REVIEWED_SHA256)
        return dict(report, report_sha256=digest)
    except (OSError, KeyError, TypeError, ValueError, IndexError, AttributeError, ArithmeticError, RecursionError):
        raise ValueError(_ERROR) from None


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args:
        print('GATE_LINEAGE_NO_ARGUMENTS_EXPECTED', file=sys.stderr)
        return 2
    try:
        print(json.dumps(load_report(), sort_keys=True, indent=2, allow_nan=False))
    except (OSError, ValueError):
        print(_ERROR, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
