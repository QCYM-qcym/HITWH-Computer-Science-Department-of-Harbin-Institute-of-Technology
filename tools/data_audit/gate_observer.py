"""Read-only measurements for an explicitly controlled artificial run.

Memory describes the current process lifetime, including imports. Directory
samples count logical bytes and reject observable changes. They are neither
atomic snapshots nor a hard disk or memory limit. Never use on untrusted trees.
"""
from __future__ import annotations

import os
from pathlib import Path
import stat
import sys

from traffic_anomaly.release_minute_cli import _lexical, _observe, _record, _signature


_MAX_ENTRIES = 256
_MAX_DEPTH = 8
_ERROR = 'DIRECTORY_OBSERVATION_FAILED'


def _windows_peak():
    import ctypes as c

    # PSAPI PROCESS_MEMORY_COUNTERS has two DWORD fields and eight SIZE_T
    # fields. The pseudo-handle for the current process must not be closed.
    class Counters(c.Structure):
        _fields_ = [('cb', c.c_uint32), ('PageFaultCount', c.c_uint32),
                    ('PeakWorkingSetSize', c.c_size_t), ('WorkingSetSize', c.c_size_t),
                    ('QuotaPeakPagedPoolUsage', c.c_size_t), ('QuotaPagedPoolUsage', c.c_size_t),
                    ('QuotaPeakNonPagedPoolUsage', c.c_size_t), ('QuotaNonPagedPoolUsage', c.c_size_t),
                    ('PagefileUsage', c.c_size_t), ('PeakPagefileUsage', c.c_size_t)]

    current = c.WinDLL('kernel32.dll').GetCurrentProcess
    current.argtypes = []
    current.restype = c.c_void_p
    query = c.WinDLL('psapi.dll').GetProcessMemoryInfo
    query.argtypes = [c.c_void_p, c.POINTER(Counters), c.c_uint32]
    query.restype = c.c_int
    counters = Counters(cb=c.sizeof(Counters))
    if query(current(), c.byref(counters), counters.cb):
        return counters.PeakWorkingSetSize
    return None


def current_peak() -> dict:
    """Return peak resident bytes observed so far. Never estimate missing data."""
    try:
        if sys.platform == 'win32':
            value = _windows_peak()
            measurement = 'WINDOWS_PEAK_WORKING_SET'
        elif sys.platform in ('linux', 'darwin'):
            import resource

            value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            # Linux getrusage(2) reports KiB. XNU getrusage(2) reports bytes.
            measurement = 'DARWIN_RUSAGE_SELF_BYTES'
            if sys.platform == 'linux' and type(value) is int:
                measurement = 'LINUX_RUSAGE_SELF_KIB'
                value *= 1024
        else:
            value = None
        if type(value) is int and value > 0:
            return dict(peak_working_set_bytes=value, measurement=measurement)
    except (ImportError, AttributeError, OSError, ValueError, TypeError, OverflowError):
        pass
    return dict(peak_working_set_bytes=None, measurement='UNAVAILABLE')


def _snapshot(root):
    observations = {}
    seen = set()
    total = 0
    remaining = _MAX_ENTRIES

    def observe_chain(path):
        for parent in reversed(path.parents):
            _observe(parent, 'directory', observations, _ERROR)
        return _observe(path, 'directory', observations, _ERROR)

    device, inode = observe_chain(root)[:2]
    seen.add((device, inode))

    def visit(path, depth):
        nonlocal total, remaining
        if depth > _MAX_DEPTH:
            raise ValueError(_ERROR)
        observe_chain(path)
        with os.scandir(path) as entries:
            for entry in entries:
                remaining -= 1
                if remaining < 0:
                    raise ValueError(_ERROR)
                child = path / entry.name
                info = child.lstat()
                directory = stat.S_ISDIR(info.st_mode)
                kind = 'directory' if directory else 'file'
                signature = _signature(info, kind, _ERROR)
                identity = signature[:2]
                if identity in seen or identity[0] != device:
                    raise ValueError(_ERROR)
                seen.add(identity)
                _record(child, kind, signature, observations, _ERROR)
                if directory:
                    visit(child, depth + 1)
                else:
                    if info.st_nlink != 1 or info.st_size < 0:
                        raise ValueError(_ERROR)
                    total += info.st_size
        observe_chain(path)

    visit(root, 0)
    return total, observations


def directory_bytes(path: Path) -> int:
    """Sample one stable task directory. Do not follow links or open files."""
    try:
        if type(path) is not type(Path()) or not path.name:
            raise ValueError(_ERROR)
        root = _lexical(str(path), _ERROR)
        first = _snapshot(root)
        if _snapshot(root) != first:
            raise ValueError(_ERROR)
        return first[0]
    except (OSError, ValueError, OverflowError, TypeError):
        raise ValueError(_ERROR) from None
