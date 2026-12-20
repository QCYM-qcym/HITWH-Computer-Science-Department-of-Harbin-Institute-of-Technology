"""Bounded, disposable samples only. No observer test starts a process."""
import ctypes
import os
from pathlib import Path
import stat
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from tools.data_audit import gate_observer as observer


def test_observe_test_process():
    result = observer.current_peak()
    assert set(result) == {'measurement', 'peak_working_set_bytes'}
    if sys.platform in ('linux', 'darwin', 'win32'):
        assert result['measurement'] != 'UNAVAILABLE'
        assert type(result['peak_working_set_bytes']) is int and result['peak_working_set_bytes'] > 0
    else:
        assert result == dict(measurement='UNAVAILABLE', peak_working_set_bytes=None)


@pytest.mark.parametrize(('platform', 'multiplier', 'name'), [
    ('linux', 1024, 'LINUX_RUSAGE_SELF_KIB'), ('darwin', 1, 'DARWIN_RUSAGE_SELF_BYTES'),
])
def test_native_rusage_units_and_self_only(monkeypatch, platform, multiplier, name):
    who = object()
    getusage = Mock(return_value=SimpleNamespace(ru_maxrss=8192))
    monkeypatch.setitem(sys.modules, 'resource', SimpleNamespace(RUSAGE_SELF=who, getrusage=getusage))
    monkeypatch.setattr(observer, 'sys', SimpleNamespace(platform=platform))
    assert observer.current_peak() == dict(measurement=name, peak_working_set_bytes=8192 * multiplier)
    getusage.assert_called_once_with(who)


@pytest.mark.parametrize('bad', [0, -1, None, True, 1.5, float('nan'), '123'])
def test_invalid_rusage_is_not_a_zero_measurement(monkeypatch, bad):
    fake = SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _: SimpleNamespace(ru_maxrss=bad))
    monkeypatch.setitem(sys.modules, 'resource', fake)
    monkeypatch.setattr(observer, 'sys', SimpleNamespace(platform='linux'))
    assert observer.current_peak() == dict(measurement='UNAVAILABLE', peak_working_set_bytes=None)


def test_unsupported_platform_and_unavailable_native_calls(monkeypatch):
    monkeypatch.setattr(observer, 'sys', SimpleNamespace(platform='other'))
    unavailable = dict(measurement='UNAVAILABLE', peak_working_set_bytes=None)
    assert observer.current_peak() == unavailable
    monkeypatch.setattr(observer, 'sys', SimpleNamespace(platform='linux'))
    monkeypatch.setitem(sys.modules, 'resource', None)
    assert observer.current_peak() == unavailable
    monkeypatch.setattr(observer, 'sys', SimpleNamespace(platform='win32'))
    monkeypatch.setattr(ctypes, 'WinDLL', Mock(side_effect=OSError('private')), raising=False)
    assert observer.current_peak() == unavailable


@pytest.mark.parametrize('success', [True, False])
def test_windows_peak_field_and_native_error(monkeypatch, success):
    def read(handle, pointer, size):
        info = pointer._obj
        assert handle == 53 and size == ctypes.sizeof(info) == info.cb
        info.PeakWorkingSetSize = 12345678
        info.WorkingSetSize = 98765
        info.PeakPagefileUsage = 99999999
        return success

    kernel = SimpleNamespace(GetCurrentProcess=Mock(return_value=53))
    psapi = SimpleNamespace(GetProcessMemoryInfo=Mock(side_effect=read))
    dlls = {'kernel32.dll': kernel, 'psapi.dll': psapi}
    monkeypatch.setattr(ctypes, 'WinDLL', lambda name, **kw: dlls[name.lower()], raising=False)
    monkeypatch.setattr(observer, 'sys', SimpleNamespace(platform='win32'))
    assert observer.current_peak() == dict(
        measurement='WINDOWS_PEAK_WORKING_SET' if success else 'UNAVAILABLE',
        peak_working_set_bytes=12345678 if success else None)
    kernel.GetCurrentProcess.assert_called_once_with()
    psapi.GetProcessMemoryInfo.assert_called_once()


def reject(path):
    with pytest.raises(ValueError, match='^DIRECTORY_OBSERVATION_FAILED$') as caught:
        observer.directory_bytes(path)
    assert caught.value.__suppress_context__


def test_counts_logical_bytes_without_opening_contents(tmp_path, monkeypatch):
    assert observer.directory_bytes(tmp_path) == 0
    (tmp_path / 'nested').mkdir()
    (tmp_path / 'nested' / '.marker').write_bytes(b'abc')
    (tmp_path / 'main').write_bytes(b'\0' * 17)
    (tmp_path / 'empty').touch()

    def forbidden(*args, **kwargs):
        pytest.fail('directory observation read file contents')

    with monkeypatch.context() as guard:
        guard.setattr('builtins.open', forbidden)
        guard.setattr(Path, 'open', forbidden)
        assert observer.directory_bytes(tmp_path) == 20


def test_unsafe_paths_do_not_start_a_scan(tmp_path, monkeypatch):
    single = tmp_path / 'single'
    single.touch()
    with monkeypatch.context() as guard:
        guard.setattr(os, 'scandir', lambda *a, **k: pytest.fail('unsafe scan'))
        for bad in (str(tmp_path), Path('.'), Path(tmp_path.anchor), tmp_path / '..' / 'bad',
                    tmp_path / 'missing', single):
            reject(bad)


def test_hardlinks_rejected(tmp_path):
    source = tmp_path / 'fixture'
    source.touch()
    try:
        (tmp_path / 'alias').hardlink_to(source)
    except OSError:
        pytest.skip('host cannot create test hardlinks')
    reject(tmp_path)


@pytest.mark.parametrize('inside', [False, True])
def test_symlink_in_ancestor_or_inside_is_never_followed(tmp_path, inside):
    child = tmp_path / 'child'
    child.mkdir()
    (child / 'deeper').mkdir()
    link = tmp_path / 'alias'
    try:
        link.symlink_to(child, target_is_directory=True)
    except OSError:
        pytest.skip('host cannot create test symlinks')
    reject(tmp_path if inside else link / 'deeper')


@pytest.mark.skipif(not hasattr(os, 'mkfifo'), reason='POSIX FIFO')
def test_special_file_is_not_counted_or_opened(tmp_path):
    os.mkfifo(tmp_path / 'pipe')
    reject(tmp_path)


def test_reparse_flags_on_otherwise_ordinary_files_rejected(tmp_path, monkeypatch):
    entry = tmp_path / 'ordinary'
    entry.touch()
    original = Path.lstat

    def fake(path):
        info = original(path)
        if path == entry:
            return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=0x400)
        return info

    monkeypatch.setattr(Path, 'lstat', fake)
    reject(tmp_path)


@pytest.mark.parametrize(('kind', 'attributes'), [
    (stat.S_IFLNK, 0), (stat.S_IFIFO, 0), (stat.S_IFDIR, 0x400),
])
def test_link_and_special_metadata_are_rejected_even_without_os_support(tmp_path, monkeypatch, kind, attributes):
    folder = tmp_path / 'private'
    folder.mkdir()
    actual = Path.lstat
    scan = os.scandir

    def fake(path):
        if path == folder:
            return SimpleNamespace(st_mode=kind, st_file_attributes=attributes)
        return actual(path)

    def guarded(path):
        assert path == tmp_path
        return scan(path)

    with monkeypatch.context() as guard:
        guard.setattr(Path, 'lstat', fake)
        guard.setattr(os, 'scandir', guarded)
        reject(tmp_path)
        reject(folder / 'missing')


@pytest.mark.parametrize('change', ['disappeared', 'resized', 'added', 'removed'])
def test_partial_directory_sample_is_rejected(tmp_path, monkeypatch, change):
    file = tmp_path / 'private'
    file.write_bytes(b'x')
    observed = []
    original = Path.lstat

    def observe(path):
        if path == file:
            observed.append(path)
            if change == 'disappeared':
                raise FileNotFoundError('private')
            if len(observed) == 2 and change == 'resized':
                file.write_bytes(b'xxx')
        return original(path)

    if change in ('added', 'removed'):
        baseline = observer._snapshot
        samples = []

        def sample(path):
            first = baseline(path)
            if not samples:
                samples.append(first)
                if change == 'added':
                    (tmp_path / 'invented').touch()
                else:
                    file.unlink()
            return first

        monkeypatch.setattr(observer, '_snapshot', sample)
    monkeypatch.setattr(Path, 'lstat', observe)
    reject(tmp_path)


def test_inventory_is_bounded_across_all_directories(tmp_path, monkeypatch):
    monkeypatch.setattr(observer, '_MAX_ENTRIES', 3)
    child = tmp_path / 'dir'
    child.mkdir()
    (tmp_path / 'a').touch()
    (child / 'b').touch()
    assert observer.directory_bytes(tmp_path) == 0
    (child / 'c').touch()
    reject(tmp_path)


def test_depth_is_bounded(tmp_path, monkeypatch):
    monkeypatch.setattr(observer, '_MAX_DEPTH', 2)
    deep = tmp_path / 'one' / 'two'
    deep.mkdir(parents=True)
    assert observer.directory_bytes(tmp_path) == 0
    (deep / 'three').mkdir()
    reject(tmp_path)
