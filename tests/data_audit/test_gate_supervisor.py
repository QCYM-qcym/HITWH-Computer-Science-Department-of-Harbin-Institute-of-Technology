"""Scope and lifecycle regressions for the fixed small artificial rehearsal."""
import json
import multiprocessing
from time import sleep

import pytest

from tools.data_audit import gate_supervisor as sup


def _message():
    return dict(pid=71, status='ARTIFICIAL_REPLAY_MATCHED', source_bytes=47631,
        source_rows=176, segment_count=4, input_common_minutes=56, training_count=18,
        calibration_count=10, registered_source_check='REJECTED_AS_EXPECTED',
        raw_manifest_sha256='a'*64, prepared_manifest_sha256='b'*64,
        measurement='WINDOWS_PEAK_WORKING_SET', peak_working_set_bytes=93450123)


def test_observation_is_private_and_never_a_run_grant():
    msg = _message()
    report = sup._receipt(msg, 71, 240_000, 1.25)
    assert report['status'] == 'ARTIFICIAL_REHEARSAL_COMPLETE'
    assert 'pid' not in report and report['pid_matched'] is True
    assert report['execution_permitted'] is False and report['model_common_valid_minutes'] is None
    assert msg == _message()


@pytest.mark.parametrize('key,value', [
    ('pid', 72), ('pid', 71.0), ('status', 'COMPLETE'), ('source_bytes', 47_632),
    ('source_rows', 176.0), ('segment_count', True), ('training_count', 0),
    ('calibration_count', 9), ('input_common_minutes', 55),
    ('raw_manifest_sha256', 'A'*64), ('prepared_manifest_sha256', 'private/path'),
    ('registered_source_check', 'PASSED'), ('comment', 'private/path'),
    ('measurement', 'UNAVAILABLE'), ('measurement', 'private/path'),
    ('peak_working_set_bytes', -1), ('peak_working_set_bytes', 2**31),
])
def test_altered_or_unbounded_child_receipts(key, value):
    with pytest.raises(ValueError, match='^REHEARSAL_FAILED$'):
        sup._receipt(dict(_message(), **{key: value}), 71, 240_000, 1.25)


@pytest.mark.parametrize('size,seconds', [(0, 2.), (256*2**20, 2.), (240_000, float('nan')), (240_000, 60.)])
def test_output_and_time_limits(size, seconds):
    with pytest.raises(ValueError, match='^REHEARSAL_FAILED$'):
        sup._receipt(_message(), 71, size, seconds)


def test_missing_peak_not_replaced_with_zero():
    out = sup._receipt(dict(_message(), measurement='UNAVAILABLE', peak_working_set_bytes=None),
                       71, 245_000, 4.5)
    assert out['peak_working_set_bytes'] is None and out['execution_permitted'] is False


def test_nonzero_exit_is_not_success():
    class Failed:
        exitcode = 1

        def join(self, wait):
            assert wait == .5

        def is_alive(self):
            return False
    with pytest.raises(ValueError, match='^REHEARSAL_FAILED$'):
        sup._join(Failed(), .5)


def test_timeout_reaps_only_owned_spawned_sleeper():
    proc = multiprocessing.get_context('spawn').Process(target=sleep, args=(10,))
    proc.start()
    try:
        with pytest.raises(ValueError, match='^REHEARSAL_FAILED$'):
            sup._join(proc, 0.01)
        assert proc.exitcode is not None and not proc.is_alive()
    finally:
        if proc.is_alive():
            proc.kill()
            proc.join(5)
        proc.close()


def test_child_failure_does_not_serialize_message_or_traceback(monkeypatch, capsys):
    monkeypatch.setattr(sup, 'rehearse', lambda: (_ for _ in ()).throw(ValueError('private/path')))
    assert sup.main([]) == 2
    out = capsys.readouterr()
    assert not out.out and json.loads(out.err) == {'error': 'REHEARSAL_FAILED'}
