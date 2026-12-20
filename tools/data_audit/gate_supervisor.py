"""Exercise one fixed artificial recipe with a bounded direct child.

No user paths, input overrides, model fitting, network or real data.
The final disk observation is a stable size, not a quota or a peak.
"""
from __future__ import annotations

import json
import math
import multiprocessing
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from time import monotonic

from traffic_anomaly import release_if_evaluation_cli as base

_FAILURE = 'REHEARSAL_FAILED'
_TIMEOUT = 60.0
_MAX_MESSAGE = 2048
_EXPECTED = dict(status='ARTIFICIAL_REPLAY_MATCHED', source_bytes=47_631,
                 source_rows=176, segment_count=4, input_common_minutes=56,
                 training_count=18, calibration_count=10,
                 registered_source_check='REJECTED_AS_EXPECTED')
_EXTRA = {'pid', 'raw_manifest_sha256', 'prepared_manifest_sha256',
          'measurement', 'peak_working_set_bytes'}


def _require(ok):
    if not ok:
        raise ValueError(_FAILURE)


def _child(folder, writer):
    """Only a short allowlisted JSON message crosses the pipe, never a package."""
    try:
        from .gate_observer import current_peak
        from .gate_trial import run_artificial

        trial = run_artificial(folder)
        _require(trial['gate'] == 'BLOCKED' and trial['execution_permitted'] is False
                 and trial['source_authentication'] == 'NOT_AUTHENTICATED'
                 and trial['model_execution'] == 'NOT_RUN' and trial['model_common_valid_minutes'] is None
                 and trial['scope'] == 'FIXED_ARTIFICIAL_176_ONLY'
                 and trial['source_sha256'] == 'e11538582584118e8d0e94605d8136ee09de9485e5a9420853f1cd9b57af11da'
                 and trial['resources']['cleanup_status'] == 'CLEANED'
                 and trial['resources']['source_content_open_count'] == 1)
        replay = trial['derivation']
        message = dict(pid=os.getpid(), status=trial['status'], source_bytes=trial['source_bytes'],
                       source_rows=trial['counts']['raw_records'], segment_count=trial['segment_count'],
                       input_common_minutes=replay['input_common_minutes'],
                       training_count=replay['training_count'], calibration_count=replay['calibration_count'],
                       registered_source_check=trial['registered_source_check'],
                       raw_manifest_sha256=trial['raw_identity']['manifest_sha256'],
                       prepared_manifest_sha256=trial['prepared_identity']['manifest_sha256'],
                       **current_peak())
        payload = json.dumps(message, allow_nan=False, separators=(',', ':')).encode()
        _require(0 < len(payload) <= _MAX_MESSAGE)
        writer.send_bytes(payload)
    except (Exception, KeyboardInterrupt):
        raise SystemExit(2) from None
    finally:
        writer.close()


def _stop(proc):
    if proc.is_alive():
        proc.terminate()
        proc.join(5)
    if proc.is_alive():
        proc.kill()
        proc.join(5)
    _require(proc.exitcode is not None and not proc.is_alive())


def _join(proc, seconds):
    proc.join(max(0., seconds))
    if proc.is_alive():
        _stop(proc)
        raise ValueError(_FAILURE)
    _require(proc.exitcode == 0)


def _receipt(message, pid, size, seconds):
    _require(type(message) is dict and message.keys() == _EXPECTED.keys() | _EXTRA)
    _require(all(type(message[k]) is type(v) and message[k] == v for k, v in _EXPECTED.items()))
    _require(type(message['pid']) is int and message['pid'] == pid and pid > 0)
    _require(type(size) is int and 47_631 < size <= 64*2**20)
    _require(type(seconds) is float and math.isfinite(seconds) and 0 <= seconds < _TIMEOUT)
    for name in ('raw_manifest_sha256', 'prepared_manifest_sha256'):
        _require(type(message[name]) is str and re.fullmatch('[a-f0-9]{64}', message[name]))
    measurement, peak = message['measurement'], message['peak_working_set_bytes']
    _require(measurement in ('WINDOWS_PEAK_WORKING_SET', 'LINUX_RUSAGE_SELF_KIB',
                             'DARWIN_RUSAGE_SELF_BYTES', 'UNAVAILABLE'))
    _require(peak is None if measurement == 'UNAVAILABLE' else type(peak) is int and 0 < peak <= 2**30)
    public = {k: v for k, v in message.items() if k != 'pid'}
    return dict(public, status='ARTIFICIAL_REHEARSAL_COMPLETE', scope='FIXED_ARTIFICIAL_176_ONLY',
                gate='BLOCKED', execution_permitted=False, observation_scope='DIRECT_CHILD_ONLY',
                source_authentication='NOT_AUTHENTICATED', model_execution='NOT_RUN',
                model_common_valid_minutes=None, pid_matched=True, reaped=True, cleanup='CLEANED',
                final_directory_bytes=size, elapsed_seconds=seconds)


def rehearse():
    """The demonstration creates and removes only its own private temporary tree."""
    from .gate_observer import directory_bytes

    started = monotonic()
    context = multiprocessing.get_context('spawn')
    try:
        with TemporaryDirectory(prefix='artificial-review-') as name:
            root = Path(name)
            _require(directory_bytes(root) == 0)
            receiver, writer = context.Pipe(duplex=False)
            proc = context.Process(target=_child, args=(root / 'trial', writer))
            try:
                proc.start()
                pid = proc.pid
                writer.close()
                _join(proc, _TIMEOUT - (monotonic() - started))
                _require(receiver.poll(0))
                message = json.loads(receiver.recv_bytes(_MAX_MESSAGE))
            finally:
                writer.close()
                receiver.close()
                if proc.pid is not None:
                    _stop(proc)
                proc.close()
            size = directory_bytes(root)
        _require(not os.path.lexists(root))
        return _receipt(message, pid, size, monotonic() - started)
    except Exception:
        raise ValueError(_FAILURE) from None


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args:
        return base._error('INVALID_ARGUMENTS')
    try:
        data = json.dumps(rehearse(), allow_nan=False, sort_keys=True)
        base._write(sys.stdout, (data + '\n').encode('utf-8'))
    except base._CLIError:
        return base._error('OUTPUT_ERROR')
    except KeyboardInterrupt:
        return base._error('INTERRUPTED')
    except Exception:
        return base._error(_FAILURE)
    return 0


if __name__ == '__main__':
    raise SystemExit(base._finish_process(main()))
