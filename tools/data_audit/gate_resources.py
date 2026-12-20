"""Check a historical three-stage artificial run without executing any stage.

All file names are fixed here. Source identities are compared using the
historical checkout conventions. This review cannot measure current memory,
authorize data access, or supply a budget for a different workload.
"""
from __future__ import annotations

from dataclasses import fields
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

from traffic_anomaly import _release_disk as disk
from traffic_anomaly import release_if_evaluation_cli as cli
from traffic_anomaly._release_file_reader import _CHUNK_BYTES
from traffic_anomaly._release_minutes import ReleaseMinuteResult
from traffic_anomaly.release_minute_contract import _same

from .c17_improved import _local_file


ROOT = Path(__file__).resolve().parents[2]
RECORD = 'docs/research/2026-11-06-release-file-verification.json'
SOURCES = ('src/core/traffic_anomaly/_release_file_reader.py', 'src/core/traffic_anomaly/_release_disk.py',
           'tests/core/test_release_file_reader.py', 'tests/core/test_release_disk.py')
_CSV = 'src/core/traffic_anomaly/_release_csv.py'
DEPENDENCIES = (_CSV, 'src/core/traffic_anomaly/_release_minutes.py',
                'src/core/traffic_anomaly/candidate_inputs.py')
_RECORD_SHA = '4d7932801c7da33e3c801106dd8388364a1847a29887cb99a1a4725ce19e9aaa'
_CSV_LF_SHA = '188db8a541887321b2362cfd5f1d76c614be2d9aa0a93f303de6eadf27fccd82'
_LIMIT = 1 << 17
_STEPS = (10000, 100000, 2099976)
_SCRATCH = ['owner.json', 'scratch.sqlite3']
_ERROR = 'RESOURCE_EVIDENCE_MISMATCH'


def _require(condition):
    if not condition:
        raise ValueError(_ERROR)


def _check(record, **expected):
    _require(_same({k: record[k] for k in expected}, expected))


def _read(name):
    path = ROOT / name
    _require(_local_file(path) == path)
    with path.open('rb') as stream:
        data = stream.read(_LIMIT + 1)
    _require(len(data) <= _LIMIT)
    return data.replace(b'\r\n', b'\n')


def _source_match(record):
    sources = record['sources']
    installed = record['installed']['files']
    _require(set(sources) == set(SOURCES) and record['installed']['status'] == 'PASS')
    for name in (*SOURCES, *DEPENDENCIES):
        data = _read(name)
        # Only this module was recorded with CRLF. Pin its canonical LF
        # identity as well, then reconstruct *exactly* the installed bytes.
        if name == _CSV:
            _require(sha256(data).hexdigest() == _CSV_LF_SHA)
            data = data.replace(b'\n', b'\r\n')
        identity = dict(byte_count=len(data), sha256=sha256(data).hexdigest())
        if name in SOURCES:
            _require(_same(sources[name], identity))
        if name.startswith('src/core/'):
            _require(_same(installed[name.removeprefix('src/core/')], identity))


def _recovery(record):
    _check(record['observer_correction'],
           first_10000_numerical_result='PASS',
           first_parent_memory='INVALID_LAUNCHER_PROCESS_OBSERVATION',
           root_cause='WINDOWS_VENV_REDIRECTOR_PID_DIFFERS_FROM_ACTUAL_RUNTIME',
           correction='PRIVATE_VERIFIED_CPYTHON314_DIRECT_BASE_WITH_VENV_ENV',
           prefix_executable_numpy_and_pid_probe='PASS', fixed_watchdog_three_cases='PASS',
           same_10000_sources_reused=True, original_evidence_preserved=True, final_native_peak_also_required=True)
    _check(record['hardkill'], status='PASS', artificial_rows=500, barrier=dict(commits=2, total_changes=500),
           actual_stage_pid_matches_popen=True, child_returncode=1, direct_child_reaped=True,
           actual_os_termination=True, retained_scratch_members=_SCRATCH, marker_status='INCOMPLETE',
           existing_scratch_refused_before_source_content_open=True, retained_scratch_metadata_unchanged=True,
           automatic_resume=False, real_data='NOT_RUN', models='NOT_RUN')


def _reader_and_disk(child, rows):
    size = child['source_bytes']
    _check(child, status='PASS', artificial_only=True, rows=rows, sources=5,
           locked_prefix_and_executable_match=True, installed_modules_verified=True,
           source_content_open_observation=[1] * 5, source_metadata_unchanged=True,
           adapter_same_stream_hashes_verified=True, extra_acceptance_source_hash_reads=0,
           scratch_removed=True, real_data='NOT_RUN', models='NOT_RUN', source_authentication='NOT_AUTHENTICATED',
           runtime_guard_attempts=[], raw=rows, eligible=rows - 4, excluded=4, source_valid_minutes=2437)
    _check(child['oracle'], all_result_fields_checked=len(fields(ReleaseMinuteResult)),
           minutes=2439, raw_records=rows)
    resources = child['resources']
    _check(resources, unique_fingerprints=rows - 2, cross_file_duplicate_groups=2, cleanup_status='CLEANED')
    plan = resources['query_plan']
    _require(any('duration_order' in item for item in plan)
             and not any('TEMP B-TREE' in item.upper() or 'SORT' in item.upper() for item in plan))
    receipts = resources['reader_receipts']
    _check(receipts, logical_rows=rows, source_content_open_count=5,
           source_bytes_consumed=size, source_authentication='NOT_AUTHENTICATED')
    files = receipts['sources']
    _require(len(files) == 5)
    for ordinal, item in enumerate(files):
        _check(item, source_ordinal=ordinal, logical_rows=rows // 5 + (rows % 5 if ordinal == 4 else 0))
        _require(type(item['source_bytes']) is int and item['source_bytes'] > 0
                 and re.fullmatch('[0-9a-f]{64}', item['source_sha256']))
    _require(sum(f['source_bytes'] for f in files) == size)
    minimum = sum((f['source_bytes'] + _CHUNK_BYTES - 1) // _CHUNK_BYTES + 1 for f in files)
    _require(type(receipts['raw_read_count']) is int and receipts['raw_read_count'] >= minimum)
    peak = resources['observed_database_high_water_bytes']
    _check(resources, database_bytes_at_close=peak)
    # Check compatibility with today's adapter maxima. These numbers are
    # observations used for a fit check, never a reconstruction of run options.
    disk._validate_budget(disk.ReleaseDiskBudget(size, rows, peak, 1800))
    return receipts, resources


def _memory(sample, limit):
    _check(sample, status='OBSERVED', source='WINDOWS_PROCESS_MEMORY_COUNTERS_EX',
           includes_interpreter_imports_and_fixture_construction=True, os_hard_memory_limit=False)
    current, peak = sample['working_set_bytes'], sample['peak_working_set_bytes']
    _require(type(current) is int and type(peak) is int and 0 < current <= peak <= limit)
    return peak


def _stage(stage, rows):
    _check(stage, rows=rows, source_generation_separate=True, observer_process_identity='VERIFIED_MATCH')
    child, supervisor = stage['child'], stage['supervisor']
    receipts, resources = _reader_and_disk(child, rows)
    _check(supervisor, status='PASS', launch_mode='VERIFIED_CPYTHON314_DIRECT_BASE_WITH_VENV_ENV',
           stop_reason=None, child_returncode=0, direct_child_reaped=True, parent_deadline_seconds=1800,
           cleanup_allowance_seconds=10, sample_interval_seconds=.2, working_set_acceptance_target_bytes=384 << 20,
           observed_scratch_members=_SCRATCH, observed_private_temp_members=[], scratch_exists_after_child=False,
           os_hard_memory_quota=False, observation_is_continuous=False, process_tree_control=False)
    elapsed, aggregation = supervisor['elapsed_seconds'], child['aggregation_seconds']
    durations = (receipts['elapsed_seconds'], resources['elapsed_seconds'], aggregation,
                 child['independent_oracle_seconds'], elapsed)
    _require(all(type(v) is float and math.isfinite(v) and v > 0 for v in durations)
             and durations[0] <= durations[1] <= aggregation
             and aggregation + durations[3] <= elapsed < supervisor['parent_deadline_seconds'])
    samples = supervisor['memory_samples']
    observed_db = supervisor['observed_database_peak_bytes']
    scratch = supervisor['observed_scratch_directory_peak_bytes']
    _require(type(samples) is int and samples > 0 and type(observed_db) is int
             and type(scratch) is int and observed_db == resources['observed_database_high_water_bytes'] < scratch)
    target = supervisor['working_set_acceptance_target_bytes']
    aggregate_peak = _memory(child['native_memory_after_aggregate'], target)
    final_peak = _memory(child['native_memory_after_oracle'], target)
    sampled = supervisor['observed_working_set_peak_bytes']
    parent_peak = supervisor['windows_native_peak_working_set_observed_bytes']
    _require(type(sampled) is int and type(parent_peak) is int
             and 0 < sampled <= parent_peak <= target and aggregate_peak <= final_peak)
    return dict(rows=rows, source_bytes=child['source_bytes'], aggregation_seconds=aggregation,
                observed_elapsed_seconds=elapsed, observed_scratch_directory_peak_bytes=scratch,
                observed_database_peak_bytes=observed_db, memory_samples=samples,
                windows_native_peak_working_set_observed_bytes=parent_peak,
                aggregate_peak_working_set_bytes=aggregate_peak, final_peak_working_set_bytes=final_peak,
                cleanup_status=resources['cleanup_status'])


def _review(record):
    _check(record, status='ARTIFICIAL_SCALE_ACCEPTANCE_PASS', evidence_kind='FRESH_ARTIFICIAL_INPUTS_ONLY',
           scope='INTERNAL_FILE_READER_AND_DISPOSABLE_EXACT_AGGREGATOR', data_gate='BLOCKED',
           source_authentication='NOT_AUTHENTICATED', real_data_read='NOT_RUN', real_feature_vectors='NOT_PRODUCED',
           real_preprocessing='NOT_RUN', real_training='NOT_RUN', real_scoring='NOT_RUN',
           real_calibration='NOT_RUN', formal_comparison='NOT_RUN',
           capacity_claim='ONLY_THE_RECORDED_ARTIFICIAL_WORKLOAD_ON_THIS_HOST')
    _recovery(record)
    _require(len(record['scale']) == len(_STEPS))
    return [_stage(s, n) for s, n in zip(record['scale'], _STEPS, strict=True)]


def review():
    """Check a locked receipt plus four sources and three installed dependencies."""
    try:
        payload = _read(RECORD)
        _require(sha256(payload).hexdigest() == _RECORD_SHA)
        record = json.loads(payload.decode('utf-8'))
        _source_match(record)
        stages = _review(record)
        summary = dict(
            status='ARTIFICIAL_SCALE_EVIDENCE_MATCHED', scope='HISTORICAL_ARTIFICIAL_WORKLOAD_ONLY',
            gate='BLOCKED', execution_permitted=False, source_authentication='NOT_AUTHENTICATED',
            real_execution_budget=None, real_execution='NOT_RUN', matched_source_count=len(SOURCES),
            dependency_count=len(DEPENDENCIES), source_comparison='LF_CANONICAL_WITH_CSV_INSTALLED_CRLF_RECONSTRUCTION',
            observer_correction='VERIFIED_MATCH', hardkill_residue='INCOMPLETE', stages=stages,
            evidence_lf_sha256=_RECORD_SHA, limitations=['NO_NEW_RESOURCE_RUN', 'NO_REAL_BUDGET',
                'NO_OS_MEMORY_QUOTA', 'DISCRETE_SAMPLES_ONLY', 'NO_PROCESS_TREE_CONTROL'])
        data = json.dumps(summary, allow_nan=False, sort_keys=True, separators=(',', ':')).encode()
        return dict(summary, review_sha256=sha256(data).hexdigest())
    except Exception:
        raise ValueError(_ERROR) from None


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args:
        return cli._error('INVALID_ARGUMENTS')
    try:
        output = json.dumps(review(), allow_nan=False, sort_keys=True, indent=2)
        cli._write(sys.stdout, (output + '\n').encode('utf-8'))
    except cli._CLIError:
        return cli._error('OUTPUT_ERROR')
    except (ValueError, OSError):
        return cli._error(_ERROR)
    return 0


if __name__ == '__main__':
    raise SystemExit(cli._finish_process(main()))
