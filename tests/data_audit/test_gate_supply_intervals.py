"""Invented minute runs: validate the full axis before trimming history."""
from copy import deepcopy
from datetime import datetime, timedelta

import pytest

from tools.data_audit import gate_occupancy, gate_supply


_ORIGIN = datetime(2026, 1, 1)
_MINUTE = timedelta(minutes=1)


def _run(offset, length):
    return dict(start=(_ORIGIN + offset * _MINUTE).isoformat(sep=' ', timespec='microseconds'),
                end=(_ORIGIN + (offset + length) * _MINUTE).isoformat(sep=' ', timespec='microseconds'),
                minutes=length)


@pytest.mark.parametrize('history', [0, 15, 30, 60])
@pytest.mark.parametrize('kind', ['adjacent', 'duplicate', 'overlap', 'reverse'])
def test_noncanonical_runs_are_rejected_before_history_can_hide_them(history, kind):
    runs = {
        'adjacent': [_run(0, 20), _run(20, 20)],
        'duplicate': [_run(0, 40), _run(0, 40)],
        'overlap': [_run(0, 40), _run(10, 40)],
        'reverse': [_run(60, 40), _run(0, 40)],
    }[kind]
    before = deepcopy(runs)
    with pytest.raises(ValueError, match='^INCONSISTENT_SUPPLY$'):
        gate_supply._minutes(runs, history)
    assert runs == before


@pytest.mark.parametrize('history', [0, 15, 30, 60])
def test_ready_minutes_match_contiguous_predecessors_and_preserve_inputs(history):
    runs = [_run(0, 40), _run(42, 34)]
    before = deepcopy(runs)
    full = {_ORIGIN + i * _MINUTE for i in (*range(40), *range(42, 76))}
    expected = {t for t in full if all(t - j * _MINUTE in full for j in range(history + 1))}
    assert gate_supply._minutes(runs, history) == expected
    assert runs == before
    assert gate_supply._minutes([], history) == set()


@pytest.mark.parametrize('history', [-1, True, False, 15.0, '15', None, 10081],
                         ids=['negative', 'true', 'false', 'float', 'text', 'none', 'over-limit'])
def test_invalid_history_is_a_safe_failure(history):
    with pytest.raises(ValueError, match='^INCONSISTENT_SUPPLY$'):
        gate_supply._minutes([_run(0, 40)], history)


@pytest.mark.parametrize('width', [15, 30])
def test_occupancy_does_not_silently_reset_history_at_an_adjacent_run(width):
    runs = [_run(0, 20), _run(20, 20)]
    # Each run alone is canonical. The combined clock is continuous, so a
    # second warm-up would manufacture lost endpoints in a past-count audit.
    with pytest.raises(ValueError, match='^INCONSISTENT_SUPPLY$'):
        gate_occupancy._past(runs, {_ORIGIN}, width)
