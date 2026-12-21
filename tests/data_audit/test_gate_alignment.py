"""Independently sweep shifts for which each H30 endpoint can contain an attack."""
from collections import Counter
from datetime import datetime, timedelta
import json

import pytest

from tools.data_audit import gate_alignment as clock, gate_profile, gate_rules


def _overlap_sweep():
    # Invert the question. For each endpoint, which shifts let ANY rule
    # touch that window? Union per endpoint before counting across endpoints.
    m = 60_000_000
    base = datetime(2017, 7, 7, 12, 32)
    epoch = (base - datetime(1970, 1, 1)) // timedelta(microseconds=1)
    intervals = [(int(s), int(e)) for d, _, c, s, e, *_ in gate_rules.read_fields()['calls']
                 if d == 'friday' and c == '-1']
    assert len(intervals) == 4
    changes = Counter()
    for i in range(32, 450):
        first = epoch + max(i - 30, 32) * m
        last = epoch + (i + 1) * m - 1
        covered = None
        for a, b in sorted((first - end // 1000 - 119999993, last - (start + 999) // 1000 - 1)
                           for start, end in intervals):
            if covered is not None:
                a = max(a, covered + 1)
            if a <= b:
                changes[a] += 1
                changes[b + 1] -= 1
                covered = b
    out, total = [], 0
    for time, n in sorted(changes.items()):
        if total < 256 <= total + n:
            out.append([time])
        elif total >= 256 > total + n:
            out[-1].append(time - 1)
        total += n
    return [[max(a, -1044606656), min(b, 7161726)] for a, b in out
            if a <= 7161726 and b >= -1044606656]


def test_separate_unconditional_and_conditional_conclusions():
    report = clock.load_report()
    assert report['history']['author_clock_assumed'] is False
    assert report['history']['friday_first_non_normal'] == 32
    assert report['history']['friday_last_non_normal_at_least'] == 434
    assert report['history']['tuesday_first_non_normal'] == -9
    assert report['history']['friday_required_h30'] == 256
    assert report['shift_us']['coarse'] == [-1044606656, 7161726]
    assert report['shift_us']['friday_upper'] == 46009427
    assert report['shift_us']['cells'] == 142
    assert report['shift_us']['intervals'] == _overlap_sweep() == [
        [-542903729, -512117092], [-492216553, 7161726]]
    assert report['whole_minutes'] == list(range(-9, 1))
    assert report['actual_shift_us'] is report['absolute_timezone'] is None
    assert report['relabelled'] is report['execution_permitted'] is False
    assert report['gate'] == 'BLOCKED' and report['model_execution'] == 'NOT_RUN'
    assert report['model_common_valid_minutes'] is None


def test_reviewed_output_and_no_input_cli(capsys):
    doc = gate_profile.ROOT / '2026-12-21-relative-clock.json'
    assert clock.main([]) == 0
    assert json.loads(capsys.readouterr().out) == json.loads(doc.read_bytes())
    assert clock.main(['other']) == 2
    assert capsys.readouterr().err == 'GATE_ALIGNMENT_NO_ARGUMENTS_EXPECTED\n'


def test_cannot_grant_authorization_or_close_gap(monkeypatch):
    for key, value in [('execution_permitted', True), ('actual_shift_us', 0),
                       ('shift_us', {'intervals': [[-542903729, 7161726]]})]:
        fake = dict(clock.load_report(), **{key: value})
        fake.pop('report_sha256')
        with monkeypatch.context() as patch:
            patch.setattr(clock, '_report', lambda: fake)
            with pytest.raises(ValueError, match='^GATE_ALIGNMENT_UNAVAILABLE$'):
                clock.load_report()
