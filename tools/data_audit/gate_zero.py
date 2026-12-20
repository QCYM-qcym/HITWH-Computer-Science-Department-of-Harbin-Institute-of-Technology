"""Necessary joint conditions for two registered audits, never a raw-source claim.

Use the published receipts for the *historical* programs. Current Python
source need not equal either checkout. No historical program or index is run.
"""
from traffic_anomaly.release_minute_contract import _same

from . import c17_payload, gate_cross, gate_profile, gate_report

REVIEWED_SHA256 = '94e22ae052fce3216531924bb0cab514f8abb4c37d22def0e56b01078dba3081'
_ERROR = 'GATE_ZERO_UNAVAILABLE'
_CONFIG = '2026-10-24-c17-g13u-config.json'
_SHARED = {
    'tools/data_audit/c17_payload.py': '6c8271c9de91b96a8cc6779a53a09c3412e86ea15435cfaaf3a9f795573d8f6d',
    'tools/data_audit/c17_improved.py': 'fa0dd43da38d6e8f91830985557798bad2bab3c125daf3385d101bfefba78b17',
}
_ADAPTER = '2ec9afe5aaf0ddc8c53d819d293d83541d94b702a10d59f63d3d0be429b845c9'


def _require(condition):
    if not condition:
        raise ValueError(_ERROR)


def _code(old, audit, baseline):
    source, run = old['minute_execution_code_identity'], audit['execution']
    _require(source['phase'] == 'MINUTES_ONLY'
             and source['status'] == 'COMPLETED_EXIT_0_SOURCE_UNCHANGED_SINCE_RECORDED_CHECKPOINT'
             and run['base_commit'] == audit['base_commit'] == baseline
             and run['status'] == 'COMPLETE_AUDIT_ONLY' and _same(run['exit_code'], 0)
             and run['source_and_G12_preserved'] is True)
    a, b = source['source_files'], run['execution_files']
    protected = audit['protected_baseline_files']
    fixed = {row['path']: row for row in protected}
    _require(audit['all_protected_bytes_and_hashes_unchanged'] is True and len(fixed) == len(protected))
    for rows, field, extras in (
            (a, 'sha256', {old['audit_config']: gate_cross.BASELINE_SHA256}),
            (b, 'local_byte_sha256', {'tools/data_audit/c17_g13u.py': _ADAPTER,
                                     'docs/research/' + _CONFIG: gate_profile.PINS[_CONFIG]})):
        expected = {**_SHARED, **extras}
        _require(len(rows) == len(expected)
                 and {item['path']: item['lf_normalized_sha256'] for item in rows} == expected)
        for item in rows:
            path = item['path']
            # The I1 configuration used CRLF on disk. Match the byte
            # identity and the LF-normalized registration separately.
            raw = gate_cross._LOCAL_CRLF if path == old['audit_config'] else expected[path]
            _require(item[field] == raw)
            if path in _SHARED:
                _require(fixed[path]['sha256'] == raw)
    return fixed


def _index(old, audit, fixed, first, cfg):
    then = old['release_record_profile']['index']
    now = audit['actual_result']['index']
    _require(then.keys() == {'basename', 'bytes', 'max_bytes', 'contains_raw_rows'})
    entries = [v for path, v in fixed.items() if path.endswith('/' + then['basename'])]
    _require(len(entries) == 1 and all(_same(size, 95752192) for size in (
        then['bytes'], old['resource_inventory']['index_bytes'], now['bytes'], entries[0]['bytes'])))
    _require(now['mode'] == audit['execution']['source_index_open_mode'] == 'READ_ONLY'
             and now['sha256_before'] == now['sha256_after'] == entries[0]['sha256']
             and then['contains_raw_rows'] is now['contains_raw_rows'] is False)
    # This hash covers four fields only. It cannot substitute for the
    # 13 shared parameters, especially labels and registration.
    _require(c17_payload._core_hash(first) == c17_payload._core_hash(cfg) == now['core_config_sha256'])
    return now['bytes']


def _coverage(old, cfg, result):
    prior = old['minute_audit']
    files = old['time_only_label_blind_profile']['files']
    _require(_same(old['release_record_profile']['duplicates'],
                   dict(unique_rows=result['input_rows'], groups=0, rows_in_groups=0, cross_file_groups=0)))
    _require(_same(cfg['unresolved_source_protocol'], 0) and _same(result['unresolved_source_protocol'], 0))
    _require(_same(cfg['supported_protocols'], prior['supported_protocols'])
             and _same(cfg['supported_protocols'], result['supported_protocols']))
    _require({int(k) for k in result['protocol_counts']} - set(cfg['supported_protocols']) == {0})
    _require(_same(prior['unplaced_invalid_rows'], 0) and _same(result['unplaced_invalid_rows'], 0))
    _require(_same(result['flow_reasons'], dict(cross_partition=454, outside_candidate_ranges=4133)))
    _require(len(files) == 5 and cfg['time']['duration_unit'] == 'us')
    for a, b in [(prior, result), *zip(prior['files'], result['files'], strict=True)]:
        _require(_same(a['protocol_counts'], b['protocol_counts']))
        _require(_same(a['flow_reasons'], dict(b['flow_reasons'],
                                               invalid_unsupported_protocol=b['protocol_counts']['0'])))
    for t, a, b in zip(files, prior['files'], result['files'], strict=True):
        _require(a['file_id'] == b['file_id'] and a['rows'] == b['rows'] == t['rows'])
        _require(_same(t['duration_formats'], dict(integer_text=t['rows'])))
        _require(b['eligible_completed_records'] - a['eligible_completed_records']
                 == b['unresolved']['eligible_record_count'])
    digits = len(str(max(t['duration_raw_max'] for t in files)))
    _require(digits == 9)
    return digits


def conditions(evidence):
    """Check preconditions on the pinned receipts, not current disk objects."""
    old, cfg, audit, _ = evidence
    first = gate_profile._read_pinned(gate_cross.BASELINE, gate_cross.BASELINE_SHA256)
    shared = gate_cross._check_baseline(first, old, cfg)
    fixed = _code(old, audit, cfg['baseline']['commit'])
    size = _index(old, audit, fixed, first, cfg)
    digits = _coverage(old, cfg, audit['actual_result'])
    return dict(shared_config_fields=shared, shared_code_files=len(_SHARED),
                i1_config_sha256_lf=gate_cross.BASELINE_SHA256, g13u_adapter_sha256_lf=_ADAPTER,
                g13u_index_bytes=size, i1_index_sha256=None, index_identical_across_runs=None,
                duration_digits_required=digits, historical_context_verified=False,
                same_nonzero_eligibility_assumed=True, exact_source_time_arithmetic_assumed=True)


def _report():
    from . import gate_population_zero, gate_zero_bounds

    profile, evidence = gate_profile.report_and_evidence()
    gate_profile.require_reviewed(profile)
    proof = conditions(evidence)
    cross = gate_cross.load_report()
    _require(profile['profile_sha256'] == cross['profile_sha256']
             and proof['shared_config_fields'] == cross['shared_config_fields'])
    result = evidence[2]['actual_result']
    targets = gate_population_zero.targets(evidence)
    q, z, k = map(sum, zip(*targets, strict=True))
    total = result['unresolved']['all_source']
    outside = total['record_count'] - q
    _require(_same(total['excluded_reasons'], dict(outside_candidate_ranges=outside, cross_partition=q-z))
             and z == total['eligible_record_count'] and len(targets) == len(profile['segments']) == 7)
    zero = dict(all_source=total['record_count'], outside=outside, registered=q, cross_partition=q-z,
                eligible=z, explicit_attack=k, attempted=0)
    policies = result['policies']
    rows = []
    for i, (segment, target) in enumerate(zip(profile['segments'], targets, strict=True)):
        counts = [policies[name]['segments'][i]['mixed'] for name in ('P_U', 'P_B', 'P_A')]
        rows.append(dict(id=segment['id'], raw=target[0], eligible=target[1],
                         explicit_attack=target[2], mixed=counts))
    return dict(schema='G13U_ZERO_RECORDS_V1', scope='CONDITIONAL_RELEASE_AGGREGATES_ONLY',
                profile_sha256=profile['profile_sha256'], supply_sha256=cross['supply_sha256'],
                cross_sha256=cross['report_sha256'], conditions=proof, zero=zero,
                registered_minutes=profile['calendar_minutes'], invalid_minutes=profile['calendar_minutes']
                - profile['valid_minutes'], conditional_nonzero_benign_minutes=profile['calendar_minutes'],
                mixed_comparisons=sum(len(row['mixed']) for row in rows),
                mixed_order=['P_U', 'P_B', 'P_A'], segments=rows,
                bounds=gate_zero_bounds.summarize(result, cross), minute_assignments=None,
                source_authentication=profile['source_authentication'], gate=profile['gate'],
                execution_permitted=profile['execution_permitted'], model_execution=cross['model_execution'],
                model_common_valid_minutes=profile['model_common_valid_minutes'],
                formal_experiments=cross['formal_experiments'])


def load_report():
    return gate_report.checked(_report, REVIEWED_SHA256, _ERROR)


def main(argv=None):
    return gate_report.emit(load_report, argv, 'GATE_ZERO')


if __name__ == '__main__':
    raise SystemExit(main())
