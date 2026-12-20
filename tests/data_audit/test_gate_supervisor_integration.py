"""One supervised artificial CLI run and simulated worker faults.

No real inputs, models, subprocess instrumentation, PID polling, or time-based
success criteria. The parent receipt deliberately exposes no process IDs.
"""
import builtins
import hashlib
import io
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock

import numpy as np
import pytest

from tests.core.release_input_cases import documents, make_config, reseal
from tests.data_audit.trial_cases import artificial_minutes
from tools.data_audit import gate_supervisor
from traffic_anomaly import release_inputs
from traffic_anomaly.release_inputs import encode_release_input_package, prepare_release_inputs


def _reference(directory, *, fault=None):
    # The real CLI test calls this without writing anything to its directory.
    source, raw, package = artificial_minutes(directory)
    config = make_config(policy='P_U', epsilon=1e-6)
    if fault == 'all_minutes':
        with pytest.MonkeyPatch.context() as worker:
            reduce = release_inputs._fit_statistics
            wrong = np.log1p(np.asarray(package.minutes.values))
            worker.setattr(release_inputs, '_fit_statistics', lambda z: reduce(wrong))
            inputs = prepare_release_inputs(package, config)
        assert release_inputs.verify_release_input_derivation(package, inputs).status == 'MATCHED'
    else:
        inputs = prepare_release_inputs(package, config)
    prepared = dict(encode_release_input_package(inputs))
    if fault == 'derived':
        edited = documents(prepared)
        edited['inputs.json']['current_values'][-1][0] += 1.
        prepared = reseal(edited)
        # The rewritten package is internally consistent, but not derived
        # from the saved minutes. A manifest check alone misses this.
        release_inputs.decode_release_input_package(prepared)
    if fault is not None:
        directory.mkdir()
        (directory / 'artificial.csv').write_bytes(source[:-1] if fault == 'short' else source)
        for name, members in (('raw', raw), ('prepared', prepared)):
            (directory / name).mkdir()
            for key, data in members.items():
                if fault == name and key == 'manifest.json':
                    data = b'!' + data[1:]  # unchanged file size
                (directory / name / key).write_bytes(data)
        if fault == 'extra':
            (directory / 'private').touch()
    total = len(source) + sum(map(len, raw.values())) + sum(map(len, prepared.values()))
    return dict(raw_manifest_sha256=hashlib.sha256(raw['manifest.json']).hexdigest(),
                prepared_manifest_sha256=hashlib.sha256(prepared['manifest.json']).hexdigest()), total


def _unique(pairs):
    assert len(dict(pairs)) == len(pairs)
    return dict(pairs)


@pytest.mark.parametrize('fault', ['none', 'raw', 'prepared', 'extra', 'short', 'stale', 'derived', 'all_minutes'])
def test_parent_checks_saved_objects_even_when_worker_claims_success(monkeypatch, fault):
    # Substitute only the process boundary. Use real readers and the
    # supervisor's own private temporary tree. Never reopen the source CSV.
    context, receiver, writer = Mock(), Mock(), Mock()
    context.Pipe.return_value = (receiver, writer)
    proc = context.Process.return_value
    proc.pid, proc.exitcode = 71, 0
    proc.is_alive.return_value = False
    receiver.poll.return_value = True
    monkeypatch.setattr(gate_supervisor.multiprocessing, 'get_context', lambda _: context)
    produced, opened = [], []

    def observe(open_file):
        def tracked(*args, **kwargs):
            target = args[0] if args else kwargs.get('file', kwargs.get('path'))
            if isinstance(target, (str, bytes, os.PathLike)):
                opened.append(Path(os.fsdecode(target)))
            return open_file(*args, **kwargs)
        return tracked

    def simulate():
        directory, _ = context.Process.call_args.kwargs['args']
        identities, size = _reference(directory, fault=fault)
        if fault == 'stale':
            identities['prepared_manifest_sha256'] = 'b' * 64
        message = dict(pid=71, status='ARTIFICIAL_REPLAY_MATCHED', source_bytes=47631,
                       source_rows=176, segment_count=4, input_common_minutes=56, training_count=18,
                       calibration_count=10, registered_source_check='REJECTED_AS_EXPECTED',
                       measurement='UNAVAILABLE', peak_working_set_bytes=None, **identities)
        receiver.recv_bytes.return_value = json.dumps(message, separators=(',', ':')).encode()
        produced.append((directory, size))
        # Observe the parent only, after the worker's exclusive writes.
        for module in (builtins, io, os):
            monkeypatch.setattr(module, 'open', observe(module.open))

    proc.start.side_effect = simulate
    if fault == 'none':
        receipt = gate_supervisor.rehearse()
        assert receipt['final_directory_bytes'] == produced[0][1]
        assert receipt['execution_permitted'] is False
        for name in ('raw', 'prepared'):
            assert produced[0][0] / name / 'manifest.json' in opened
    else:
        with pytest.raises(ValueError, match='^REHEARSAL_FAILED$'):
            gate_supervisor.rehearse()
    assert len(produced) == 1 and not produced[0][0].parent.exists()
    assert all(path.name != 'artificial.csv' for path in opened)
    receiver.recv_bytes.assert_called_once()
    proc.close.assert_called_once()


def test_identical_warmup_values_cannot_certify_the_actual_fit_trace(tmp_path, monkeypatch):
    from tools.data_audit import gate_trial_statistics

    _, _, package = artificial_minutes(tmp_path)
    config = make_config()
    expected = prepare_release_inputs(package, config)
    assert expected.labels.fit_indices == tuple(range(30, 48))
    rows = package.minutes.values
    assert rows[:18] == rows[30:48]
    reduce = release_inputs._fit_statistics
    with monkeypatch.context() as worker:
        worker.setattr(release_inputs, '_fit_statistics', lambda z: reduce(np.log1p(np.asarray(rows[:18]))))
        alternate = prepare_release_inputs(package, config)
    assert alternate.identity == expected.identity
    assert gate_trial_statistics.verify_statistics(package, alternate) is None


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
