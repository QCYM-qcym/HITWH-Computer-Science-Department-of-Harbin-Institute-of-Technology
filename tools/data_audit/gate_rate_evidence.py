"""Reconcile the five unused rate issues in the pinned I1 / G13U aggregates.

In this snapshot each file has as many flagged source rows as qualifying
issues in its registered ranges. Each issue is in a separate G13U-valid
minute. This inference cannot generally be made for a tainted bucket, whose
raw flags need not belong to its eligible records. No filter is applied.
"""
from __future__ import annotations

from datetime import datetime

from traffic_anomaly import _release_csv as csv
from traffic_anomaly.release_minute_contract import _same

from . import gate_days, gate_lineage, gate_profile, gate_supply
from .c17_g13u import POLICIES
from .c17_payload import _filter_impact

_ERROR = 'GATE_RATE_MISMATCH'
_RATES = ('Flow Bytes/s', 'Flow Packets/s')
_PER_FILE = (3, 0, 1, 1, 0)


def _require(condition):
    if not condition:
        raise ValueError(_ERROR)


def _scope(old, cfg, result):
    time = old['time_only_label_blind_profile']
    profile = old['release_record_profile']
    legacy = old['minute_audit']
    gate_profile._columns(old, cfg, result)
    numeric = cfg['numeric_columns']
    _require(old['all_five_headers_identical'] is True and len(old['header']) == 91
             and old['header'] == cfg['expected_header'] == list(csv.EXPECTED_HEADER)
             and type(numeric) is list and len(numeric) == len(csv._NUMERIC_COLUMNS)
             and set(numeric) == csv._NUMERIC_COLUMNS and set(_RATES) <= set(numeric)
             and set(_RATES).isdisjoint(cfg['columns'].values()))
    _require(_same(cfg['time'], dict(formats=['%Y-%m-%d %H:%M:%S.%f'], duration_unit='us',
             interpretation='AUTHOR_UTC_US_HYPOTHESIS_NOT_EXACT_RELEASE_GENERATION_BINDING',
             availability='FLOW_END_PROXY_NOT_VERIFIED_EXPORT_TIME',
             encoded_timestamp_grid_us=1, physical_quantization='UNVERIFIED')))
    _require(time['utc_status'] == 'TEXT_HAS_NO_OFFSET_AUTHOR_SOURCE_CLAIMS_UTC_EXACT_GENERATION_NOT_BOUND'
             and time['duration_status'] == 'RAW_NUMERIC_UNIT_NOT_SELF_DESCRIBING_ENDS_COMPUTED_UNDER_US_HYPOTHESIS'
             and time['label_or_attempted_values_used'] is False
             and _same(time['candidate_registration'], cfg['candidate_registration'])
             and _same(old['candidate_registration'], cfg['candidate_registration']))
    _require(profile['status'] == 'COMPLETE_RELEASE_RECORD_PROFILE'
             and profile['time_semantics'] == 'SOURCE_CLOCK_ONLY_TIMEZONE_AND_RELEASE_BINDING_NOT_CERTIFIED'
             and _same(profile['duplicates'], dict(unique_rows=result['input_rows'], groups=0,
                                                   rows_in_groups=0, cross_file_groups=0))
             and result['candidate']['numeric_history_vectors'] == 'NOT_RUN'
             and legacy['status'] == result['status'] == 'COMPLETE_AUDIT_ONLY'
             and legacy['extraction_receipt_binding'] == result['extraction_receipt_binding'] == 'VERIFIED'
             and legacy['source_sha_binding'] == 'VERIFIED_AGAINST_COMPLETE_FIRST_PASS_INDEX'
             and result['source_sha_binding'] == 'VERIFIED_BEFORE_AND_AFTER_AGAINST_READ_ONLY_PROFILE_INDEX'
             and _same(legacy['unplaced_invalid_rows'], 0) and _same(legacy['input_rows'], result['input_rows'])
             and set(legacy['conditional']) == set(result['policies']) == set(POLICIES))
    return time, profile, legacy


def _files(time, profile, legacy, cfg, days):
    # If both fields have n positive infinities among n zero-duration
    # rows, these are the same n rows, not 2n separate records.
    specials = {}
    for i, (day, name, binding, clock, fields, rates, prior, n) in enumerate(zip(
            days, cfg['expected_input_order'], cfg['expected_inputs'], time['files'], profile['files'],
            time['rate_arithmetic_crosscheck'], legacy['files'], _PER_FILE, strict=True), 1):
        rows = day['rows']
        _require(clock['file'] == name == rates['file'] and prior['file_id'] == fields['file_id'] == f'input_{i}'
                 and _same(prior['rows'], rows)
                 and _same(binding, dict(bytes=fields['bytes'], sha256=fields['sha256']))
                 and _same(binding, dict(bytes=clock['bytes'], sha256=clock['sha256_from_controlled_extraction_log'])))
        _require(_same(clock['zero_duration'], n) and _same(clock['invalid_duration'], 0)
                 and _same(clock['duration_raw_min'], 0 if n else 1)
                 and _same(clock['negative_duration'], 0) and _same(clock['invalid_timestamp'], 0)
                 and _same(clock['fractional_digit_counts'], {'6': rows})
                 and _same(clock['timestamp_formats'], {'ISO_NAIVE_24H': rows})
                 and _same(clock['duration_formats'], {'integer_text': rows}))
        checks = {kind + suffix: rows - n for kind in ('byte', 'packet')
                  for suffix in ('_rate_checked', '_rate_matches_us_formula')}
        if n:
            checks['nonfinite_rate_inputs'] = n
            specials[name] = {key + ':positive_infinity': n for key in _RATES}
            for direction in ('Fwd', 'Bwd'):
                specials[name][f'Total Length of {direction} Packet:finite_other'] = n
        _require(rates['scope'] == 'SAME_GENERATOR_INTERNAL_ARITHMETIC_ONLY_NOT_INDEPENDENT_UNIT_CERTIFICATION'
                 and _same(rates['counts'], checks))
        expected = {key: dict(missing=0, nonfinite=n if key in _RATES else 0, unparseable_numeric=0)
                    for key in csv.EXPECTED_HEADER}
        _require(_same(fields['fields'], expected) and _same(fields['source_field_issue_rows'], n)
                 and _same(fields['dropna_like_rows'], 0) and _same(fields['all_column_complete_case_rows'], rows - n)
                 and _same(fields['g12_valid_rows'], rows) and _same(fields['g12_invalid'], {})
                 and _same(fields['g12_valid_with_other_field_issue_rows'], n))
    _require(_same(time['zero_duration_numeric_specials'], specials))


def _impact(row):
    # Reuse the writer's single-issue, non-empty bucket projection. Two is
    # the minimum possible bucket size here, not a claim about its count.
    reported = row['all_column_filter_impact']
    marks = gate_supply._minutes(reported['affected_intervals'])
    witness = {t: dict(n=2, other_field_issues=1) for t in marks}
    _require(_same(reported, _filter_impact(witness, marks)))
    return marks


def _positions(cfg, result, time, legacy, days, zero):
    specs = gate_profile._segments(cfg, result, cfg['expected_inputs'])
    groups = [legacy['conditional'][p] for p in POLICIES] + [result['policies'][p] for p in POLICIES]
    total = _impact(result)
    _require(total == _impact(legacy) and len(total) == sum(_PER_FILE))
    for day, n, *rows in zip(days, _PER_FILE, *(g['days'] for g in groups), strict=True):
        expected = {t for t in total if t.date().isoformat() == day['day']}
        _require(len(expected) == n and all(r['day'] == day['day'] and _impact(r) == expected for r in rows))

    ordered = []
    for spec, timing, prior, diag, channels, *rows in zip(
            specs, time['time_only_candidate_supply'], zero['registered_segments'],
            result['unresolved']['segments'], result['record_channels']['segments'],
            *(g['segments'] for g in groups), strict=True):
        # G12 had different validity because it excluded protocol 0. Only
        # the G13U run must contain every flagged minute in this release.
        valid = gate_supply._minutes(rows[-1]['valid_intervals'])
        paired = tuple(zip(rows[:len(POLICIES)], rows[len(POLICIES):], strict=True))
        gate_lineage._segment_delta(spec, timing, prior, diag, channels, paired)
        expected = total & valid
        for i, row in enumerate(rows):
            _require((row['id'], row['role']) == (spec['id'], spec['role']) and _impact(row) == expected)
            if i >= len(POLICIES):
                _require(_same(row['valid_intervals'], rows[-1]['valid_intervals']))
        ordered.extend(sorted(expected))
    _require(ordered == sorted(total))
    return tuple(ordered)


def validate(old, cfg, result) -> tuple[datetime, ...]:
    """Return naive completion-clock minutes. Requires the already pinned public documents."""
    try:
        time, profile, legacy = _scope(old, cfg, result)
        days = gate_days.summarize(old, cfg, result)
        _files(time, profile, legacy, cfg, days)
        zero = old['protocol0_investigation']['post_registration_protocol0_label_crosscheck']
        return _positions(cfg, result, time, legacy, days, zero)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ArithmeticError):
        raise ValueError(_ERROR) from None
