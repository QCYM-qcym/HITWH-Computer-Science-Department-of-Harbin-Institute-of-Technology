"""Four label classes on the reviewed I1 and G13U test axes.

Only for the pinned aggregate pair, after the lineage and history checks.
These are conditional margins. No per-minute labels are assigned.
"""
from collections import Counter

from traffic_anomaly.release_minute_contract import _same

from . import gate_lineage, gate_profile
from .c17_g13u import POLICIES
from .gate_supply import _count, _labels, _minutes

_ERROR = 'GATE_CROSS_DAYS_MISMATCH'


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _difference(whole, part):
    # Counter subtraction with '-' silently drops negative and zero cells.
    remainder = whole.copy()
    remainder.subtract(part)
    _require(all(n >= 0 for n in remainder.values()))
    return remainder


def _classes(rows, n, width=0):
    counts = []
    for row in rows:
        if width:
            item = row['history'][str(width)]
            _require(_count(item['input_valid']) == n)
            value = _labels(item['current_label_counts'], n)
            if width == 30:
                _require(_same(value, row['common_label_counts'])
                         and _count(row['common_input_valid']) == n)
        else:
            total = _count(row['calendar_minutes'])
            invalid = _count(row['invalid_minutes'])
            _require(_count(row['input_valid']) == n == total - invalid)
            value = _labels(row, total)
            # I1 includes invalid minutes in UNKNOWN, including some
            # with Attempted records. Subtract invalid minutes just once.
            value['unknown'] -= invalid
        counts.append(value)
    u, b, a = counts
    _require(b['unknown'] == a['unknown'] == 0 and u['normal'] == a['normal'])
    # N clean normal, A attack without Attempted, T Attempted without
    # attack, X both. P_B promotes T to normal and X to attack.
    cells = Counter(N=u['normal'], A=u['attack'], T=b['normal'] - u['normal'],
                    X=b['attack'] - u['attack'])
    _require(cells['T'] + cells['X'] == u['unknown']
             and min(cells.values()) >= 0 and cells.total() == n)
    if width != 15:
        prefix = 'common_' if width else ''
        key = prefix + 'attack_excluded_by_attempted'
        _require([_count(row[key]) for row in rows] == [cells['X'], 0, 0])
        for row, label in zip(rows, counts, strict=True):
            missing = 'common_attack_excluded_unknown' if width else 'attack_present_unknown'
            _require(_count(row[prefix + 'attack_present'])
                     == label['attack'] + _count(row[missing]))
        if width:
            _require([_count(row['common_attack_excluded_unknown']) for row in rows]
                     == [cells['X'], 0, 0])
    return cells


def _day(spec, timing, prior, diagnostic, channels, pairs):
    changed = gate_lineage._segment_delta(spec, timing, prior, diagnostic, channels, pairs)
    before, after = zip(*pairs, strict=True)
    runs = after[0]['valid_intervals']
    _require(len(runs) in (1, 2) and runs[-1]['minutes'] > 30
             and (len(runs) == 1 or runs[0]['minutes'] == 1))
    valid = _minutes(runs)
    h15, h30 = (_minutes(runs, n) for n in (15, 30))
    occupied = valid & _minutes(diagnostic['occupied_intervals'])
    _require(len(occupied) == changed['added_valid_minutes'])
    for old, new in pairs:
        _require(_same(new['valid_intervals'], runs)
                 and _count(old['attempted']) == _count(new['attempted'])
                 and _count(old['attack_present']) == _count(new['attack_present']))
    total = _classes(after, len(valid))
    _require(all(_count(row['attempted']) == total['T'] + total['X'] for row in after)
             and [_count(row['attack_present_unknown']) for row in after] == [total['X'], 0, 0])
    overlap = _difference(total, _classes(before, changed['old_valid_minutes']))
    _require(overlap.total() == len(occupied))
    middle = _classes(after, len(h15), 15)
    common = _classes(after, len(h30), 30)
    second = _difference(middle, common)
    early = _difference(total, middle)
    isolated = Counter(N=len(runs) - 1, A=0, T=0, X=0)
    # A singleton is identifiable here only because the entire first
    # residual consists of N. Never assign its class by time alone.
    _require(not isolated.total() or early['N'] == early.total())
    first = _difference(early, isolated)
    flags = tuple(t in occupied for t in sorted(valid - h30))
    _require(first.total() == second.total() == 15 and len(flags) == 30 + isolated.total())
    return dict(day=changed['day'], all=dict(total), common=dict(common), overlap=dict(overlap),
                first=dict(first), second=dict(second), isolated=dict(isolated), flags=flags)


def _sources(old, cfg, result):
    # The outer profile authenticates the archive/evidence digests. Here
    # compare the two audits' backing files and the reviewed rule settings.
    legacy = old['minute_audit']
    _require(legacy['source_sha_binding'] == 'VERIFIED_AGAINST_COMPLETE_FIRST_PASS_INDEX'
             and result['source_sha_binding'] == 'VERIFIED_BEFORE_AND_AFTER_AGAINST_READ_ONLY_PROFILE_INDEX'
             and legacy['extraction_receipt_binding'] == result['extraction_receipt_binding'] == 'VERIFIED'
             and old['file_id_order'] == cfg['expected_input_order']
             and _same(cfg['labels']['policy'], {'status': 'AUDIT_ONLY', 'attempted': 'unknown'}))
    for name, identity, record, time, prior, current in zip(
            cfg['expected_input_order'], cfg['expected_inputs'], old['release_record_profile']['files'],
            old['time_only_label_blind_profile']['files'], legacy['files'], result['files'], strict=True):
        _require(name == time['file'] and prior['file_id'] == record['file_id'] == current['file_id']
                 and _same(identity, dict(bytes=record['bytes'], sha256=record['sha256']))
                 and _same(identity, dict(bytes=time['bytes'], sha256=time['sha256_from_controlled_extraction_log'])))
        for key in ('rows', 'protocol_counts', 'label_category_counts', 'in_candidate_ranges'):
            _require(_same(prior[key], current[key]))


def days(old, cfg, result):
    """Return Tuesday–Friday margins and chronological warmup flags."""
    try:
        legacy = old['minute_audit']
        timing = old['time_only_label_blind_profile']
        zero = old['protocol0_investigation']['post_registration_protocol0_label_crosscheck']
        rules = cfg['preserved_rules']
        _require(old['audit_config'] == cfg['baseline']['config']
                 and rules['registered_segments'] == 'IDENTICAL_TO_G12'
                 and _same(rules['minute_seconds'], 60) and _same(rules['history_minutes'], [15, 30])
                 and _same(old['candidate_registration'], cfg['candidate_registration'])
                 and _same(timing['candidate_registration'], cfg['candidate_registration']))
        _sources(old, cfg, result)
        gate_profile._vocabulary(cfg, result)
        gate_profile._columns(old, cfg, result)
        specs = gate_profile._segments(cfg, result, cfg['expected_inputs'])
        for key in ('input_rows', 'label_category_counts', 'protocol_counts'):
            _require(_same(legacy[key], result[key]))
        pairs = []
        for audit, key in ((legacy, 'conditional'), (result, 'policies')):
            _require(_same(audit['unplaced_invalid_rows'], 0) and not audit['label_anomalies']
                     and set(audit[key]) == set(POLICIES))
        for policy in POLICIES:
            a, b = legacy['conditional'][policy], result['policies'][policy]
            _require(a['policy_status'] == b['policy_status'] == 'AUDIT_ONLY_NOT_ACCEPTED_LABEL_POLICY')
            pairs.append(zip(a['segments'], b['segments'], strict=True))
        records = zip(specs, timing['time_only_candidate_supply'], zero['registered_segments'],
                      result['unresolved']['segments'], result['record_channels']['segments'],
                      *pairs, strict=True)
        return [_day(spec, clock, prior, diagnostic, channels, policies)
                for spec, clock, prior, diagnostic, channels, *policies in records
                if spec['role'] == 'test']
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, ArithmeticError):
        raise ValueError(_ERROR) from None
