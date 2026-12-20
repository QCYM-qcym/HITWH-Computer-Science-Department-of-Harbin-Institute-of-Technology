"""One supervised artificial CLI run, checked against the in-memory CSV path.

No real inputs, models, subprocess instrumentation, PID polling, or time-based
success criteria. The parent receipt deliberately exposes no process IDs.
"""
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys

import pytest

from tests.core.release_input_cases import make_config
from tools.data_audit import gate_supervisor
from traffic_anomaly._release_csv import ReleaseFixtureBudget, _parse_release_csv
from traffic_anomaly._release_minutes import ReleaseSegment, _aggregate_release_minutes
from traffic_anomaly.release_example import build_release_example
from traffic_anomaly.release_inputs import encode_release_input_package, prepare_release_inputs
from traffic_anomaly.release_minute_contract import (
    decode_release_minute_package, encode_release_minute_package,
)


def _reference(directory):
    # Reconstruct the two expected manifests without invoking the supervisor,
    # its worker, SQLite or any disk codecs. Only artificial statistics are fit.
    sample = dict(build_release_example(source_csv_path=directory / 'artificial.csv').members)
    source = sample['artificial.csv']
    assert len(source) == 47631
    assert hashlib.sha256(source).hexdigest() == 'e11538582584118e8d0e94605d8136ee09de9485e5a9420853f1cd9b57af11da'
    rows = json.loads(sample['recipe.json'])['segments']
    segments = tuple(ReleaseSegment(r['id'], r['role'], datetime.fromisoformat(r['start']),
                                    datetime.fromisoformat(r['end'])) for r in rows)
    batch = _parse_release_csv((source,), budget=ReleaseFixtureBudget(max_rows=176))
    minutes = _aggregate_release_minutes(batch, segments, max_minutes=176)
    raw = dict(encode_release_minute_package(minutes, segments))
    package = decode_release_minute_package(raw)
    inputs = prepare_release_inputs(package, make_config(policy='P_U', epsilon=1e-6))
    prepared = dict(encode_release_input_package(inputs))
    total = len(source) + sum(map(len, raw.values())) + sum(map(len, prepared.values()))
    return dict(raw_manifest_sha256=hashlib.sha256(raw['manifest.json']).hexdigest(),
                prepared_manifest_sha256=hashlib.sha256(prepared['manifest.json']).hexdigest()), total


def _unique(pairs):
    assert len(dict(pairs)) == len(pairs)
    return dict(pairs)


def test_spawned_artificial_run_binds_both_manifests_and_cleans_up(tmp_path):
    identities, final_bytes = _reference(tmp_path)
    # Use a fresh temporary root with a distinctive name. Only the supervisor
    # creates and cleans its own working directory; the CLI takes no paths.
    scratch = tmp_path / 'private temporary root'
    scratch.mkdir()
    env = dict(os.environ, TMP=str(scratch), TEMP=str(scratch), TMPDIR=str(scratch))
    proc = subprocess.run(
        [sys.executable, '-B', '-X', 'utf8', '-m', 'tools.data_audit.gate_supervisor'],
        cwd=Path(__file__).resolve().parents[2], env=env, stdin=subprocess.DEVNULL,
        capture_output=True, timeout=120)
    assert proc.returncode == 0 and not proc.stderr
    assert not list(scratch.iterdir())
    assert 0 < len(proc.stdout) <= 4096
    receipt = json.loads(proc.stdout.decode('utf-8'), object_pairs_hook=_unique)
    # An exact key set and only fixed strings (or independent digests) also
    # exclude paths, raw values, PID numbers and unreviewed nested objects.
    expected = dict(status='ARTIFICIAL_REHEARSAL_COMPLETE', scope='FIXED_ARTIFICIAL_176_ONLY',
                    gate='BLOCKED', execution_permitted=False, model_execution='NOT_RUN',
                    model_common_valid_minutes=None, pid_matched=True, reaped=True, cleanup='CLEANED',
                    source_bytes=47631, source_rows=176, segment_count=4,
                    input_common_minutes=sum(n - 30 for n in (48, 40, 40, 48)),
                    training_count=18, calibration_count=10,
                    registered_source_check='REJECTED_AS_EXPECTED', source_authentication='NOT_AUTHENTICATED',
                    observation_scope='DIRECT_CHILD_ONLY', **identities)
    assert set(receipt) == set(expected) | {
        'measurement', 'peak_working_set_bytes', 'final_directory_bytes', 'elapsed_seconds'}
    for key, value in expected.items():
        assert type(receipt[key]) is type(value) and receipt[key] == value
    elapsed = receipt['elapsed_seconds']
    assert type(elapsed) is float and math.isfinite(elapsed) and elapsed >= 0
    size = receipt['final_directory_bytes']
    assert type(size) is int and size == final_bytes
    kind, peak = receipt['measurement'], receipt['peak_working_set_bytes']
    if kind == 'UNAVAILABLE':
        assert peak is None
    else:
        assert kind == {'win32': 'WINDOWS_PEAK_WORKING_SET', 'linux': 'LINUX_RUSAGE_SELF_KIB',
                        'darwin': 'DARWIN_RUSAGE_SELF_BYTES'}[sys.platform]
        assert type(peak) is int and peak > 0


@pytest.mark.parametrize('args', [
    ['--source', 'private/rows'], ['--run'], ['--output=private.html'], ['--help'], ['--'], ['private'],
])
def test_cli_refuses_all_arguments_before_startup(monkeypatch, capsys, args):
    def forbidden():
        pytest.fail('invocation with arguments reached the rehearsal')

    monkeypatch.setattr(gate_supervisor, 'rehearse', forbidden)
    monkeypatch.setattr(sys, 'argv', ['gate_supervisor', *args])
    assert gate_supervisor.main() == 2
    assert capsys.readouterr() == ('', '{"error":"INVALID_ARGUMENTS"}\n')
