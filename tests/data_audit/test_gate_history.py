"""Partial identification tests on aggregate data and invented Boolean histories."""
from copy import deepcopy
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
import pytest

from tools.data_audit import gate_history as check, gate_profile, gate_supply


@pytest.fixture(scope='module')
def report():
    return check.load_report()


def test_report_keeps_current_denominator_and_paired_bounds(report):
    assert report['model_common_valid_minutes'] is None
    assert report['gate'] == 'BLOCKED' and report['execution_permitted'] is False
    assert report['model_execution'] == report['formal_experiments'] == 'NOT_RUN'
    assert report['profile_sha256'] == gate_profile.REVIEWED_PROFILE_SHA256
    assert report['supply_sha256'] == gate_profile.PINS['2026-10-24-c17-g13u-audit.json']
    assert report['source_authentication'] == 'NOT_AUTHENTICATED'
    assert report['source_common_test_minutes'] == 1831
    assert report['history_used_to_restrict_test'] is False
    view = report['view']
    assert view['P_U'] == view['P_A'] == dict(current=1128, full=792, affected=336,
                                               near=[231, 232], far_only=[104, 105])
    assert view['P_B'] == dict(current=1421, full=956, affected=465, near=[294, 297], far_only=[168, 171])
    for name, total in view.items():
        assert sum(d['current'] for d in report['days'][name]) == total['current']
        for row in [total, *report['days'][name]]:
            assert row['current'] == row['full'] + row['affected']
            assert all(x + y == row['affected'] for x, y in zip(row['near'], reversed(row['far_only']), strict=True))
    assert report['thursday_short_only_pairs'] == [[0, 0], [0, 1], [0, 2], [0, 3], [1, 2], [1, 3]]
    assert report['days']['P_U'][0]['short_only'] == [6, 6]
    assert report['days']['P_B'][0]['short_only'] == [8, 8]
    body = report.copy()
    digest = body.pop('report_sha256')
    raw = json.dumps(body, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()
    assert sha256(raw).hexdigest() == digest == check.REVIEWED_SHA256
    assert len(raw) < 8192 and b'valid_intervals' not in raw


def test_tuesday_remaining_eligible_prefix_pairs_without_a_suffix_formula():
    # The long run starts with 15 normals, then 7 (U) or 8 (B) of the
    # next 15. There is also one isolated normal minute before this run.
    # Each further run contributing to H15-H30 loses 15 to warm-up.
    pool = set()
    for extra in combinations(range(15, 30), 8):
        b = set(range(15)).union(extra)
        yb = sum(set(range(i-15, i+1)) <= b for i in range(15, 30))
        if 298 - 245 - yb > 15 * ((359 - 298 - 16) // 15):
            continue
        assert 29 not in b
        for missing in extra:
            u = b - {missing}
            yu = sum(set(range(i-15, i+1)) <= u for i in range(15, 30))
            if 296 - 245 - yu > 15 * ((358 - 296 - 16) // 15):
                continue
            # Identical normal sets after 29; both non-normal at position 29.
            if 296 - yu == 298 - yb:
                pool.add((yu, yb))
    assert pool == {(6, 8)}


def _witness(thursday, yu, yb):
    # Hypothetical normal/non-normal assignments, not recovered observations.
    # Tuesday's isolated valid minute is separate from its 484-minute run.
    if not thursday:
        u, b = np.zeros((2, 484), dtype=bool)
        for left, right in ((0, 23), (92, 189), (215, 316), (347, 484)):
            u[left:right] = b[left:right] = True
        u[21] = False
        return u, b
    u, b = np.zeros((2, 482), dtype=bool)
    u[:15] = b[:15] = True
    u[0 if yu else 1] = False
    positions = [[18, 19, 20], [15, 18, 19], [15, 16, 18], [15, 16, 17]][yb]
    u[positions[:2]] = b[positions] = True
    for start, u_len, b_len in ((41, 242, 244), (300, 30-yu, 30-yu), (340, 15, 21+yu-yb),
                                (370, 4, 7-yu+yb), (390, 12, 12), (410, 12, 12),
                                (430, 12, 12), (450, 10+yu, 10+yu)):
        u[start:start+u_len] = b[start:start+b_len] = True
    return u, b


def test_complete_run_examples_meet_disclosed_normal_constraints(report):
    policy = gate_profile.read_evidence()[2]['actual_result']['policies']
    for day, pairs in ((0, [[6, 8]]), (2, report['thursday_short_only_pairs'])):
        for yu, yb in pairs:
            u, b = _witness(day == 2, yu, yb)
            assert np.all(u <= b)
            for key, x, y in [('P_U', u, yu), ('P_B', b, yb), ('P_A', u, yu)]:
                source = policy[key]['segments'][3+day]
                intervals = source['valid_intervals']
                offset = int(day == 0)
                assert [v['minutes'] for v in intervals] == [1]*offset + [len(x)]
                assert int(x.sum()) + offset == source['normal']
                times = sorted(gate_supply._minutes(intervals))[offset:]
                high = gate_supply._minutes(policy[key]['high_completion']['high_intervals'])
                assert all(bit for bit, stamp in zip(x, times, strict=True) if stamp in high)
                checks = []
                for h in (15, 30):
                    counts = source['history'][str(h)]
                    complete = sliding_window_view(x, h + 1).all(axis=1)
                    assert len(complete) == counts['input_valid']
                    assert int(x[h:].sum()) == counts['current_label_counts']['normal']
                    assert int(complete.sum()) == counts['normal_eligible']
                    checks.append(complete)
                short, full = checks
                assert int(short[:15].sum()) == y
                row = report['days'][key][day]
                near = int((x[30:] & ~short[15:]).sum())
                far = int((x[30:] & short[15:] & ~full).sum())
                assert near + far == row['affected']
                assert row['near'][0] <= near <= row['near'][1]
                assert row['far_only'][0] <= far <= row['far_only'][1]


@pytest.mark.parametrize('field,bad', [
    ('current', 336), ('near', [44, 46]), ('day', '2017-07-05'), ('short_only', [6.0, 6]),
    ('full', True), ('affected', 90.0), ('far_only', [46, 46]), ('unexpected', None),
])
def test_reject_inconsistent_policy_projection(report, monkeypatch, field, bad):
    rows = deepcopy(report['days'])
    rows['P_U'][0][field] = bad
    pairs = [{(6, 8)}, {(15, 15)}, set(map(tuple, report['thursday_short_only_pairs'])), {(15, 15)}]
    monkeypatch.setattr(check.gate_history_bounds, '_with_pairs', lambda *args: (rows, pairs))
    with pytest.raises(ValueError):
        check._report()


def test_invented_rows_through_full_codec_reproduce_joint_extremes(report):
    """Actual timestamps and labels here are artificial. Only the margins are matched."""
    from datetime import datetime, timedelta
    from tests.core.release_minute_package_cases import make_result
    from tools.data_audit.gate_history_replay import measure
    from traffic_anomaly._release_minutes import ReleaseSegment

    start = datetime(2026, 1, 1)
    segment = ReleaseSegment('constructed', 'test', start, start + timedelta(minutes=482))
    seen = set()
    for yu, yb in report['thursday_short_only_pairs']:
        u, b = _witness(True, yu, yb)
        rows = []
        for i, (normal, extended) in enumerate(zip(u, b, strict=True)):
            row = dict(id=str(i), Timestamp=(start + timedelta(minutes=i)).strftime('%Y-%m-%d %H:%M:%S.%f'))
            if not extended:
                row['Label'] = 'Portscan'
            elif not normal:
                row.update({'Label': 'Botnet - Attempted', 'Attempted Category': '0'})
            rows.append(row)
        source = make_result((tuple(rows),), (segment,))
        result = measure(source, (segment,))
        for policy, y in [('P_U', yu), ('P_A', yu), ('P_B', yb)]:
            reference = report['days'][policy][2]
            actual, = result[policy]
            for key in ('current', 'full', 'affected'):
                assert actual[key] == reference[key]
            assert actual['near'] == reference['near'][0] + y
            assert actual['far_only'] == reference['far_only'][1] - y
        seen.add((result['P_U'][0]['near'], result['P_B'][0]['near']))
    assert seen == {(95, 98), (95, 99), (95, 100), (95, 101), (96, 100), (96, 101)}


@pytest.mark.parametrize('field,bad', [
    ('report_sha256', None), ('source_authentication', 'OK'), ('model_common_valid_minutes', 0),
    ('model_execution', 'OK'), ('formal_experiments', 'OK'), ('execution_permitted', 0), ('gate', 'PASS'),
])
def test_even_a_matching_digest_cannot_admit_new_execution_claims(report, field, bad):
    body = report.copy()
    body.pop('report_sha256')
    body[field] = bad
    with pytest.raises(ValueError, match='^DENIED$'):
        check.gate_report.checked(lambda: body, gate_profile._profile_digest(body), 'DENIED')


def test_cli_has_no_source_arguments_or_error_echo(monkeypatch, capsys):
    def fail():
        raise OSError('private input name')
    monkeypatch.setattr(gate_profile, 'report_and_evidence', fail)
    assert check.main(['sample.csv']) == 2
    assert capsys.readouterr() == ('', 'GATE_HISTORY_NO_ARGUMENTS_EXPECTED\n')
    assert check.main([]) == 2
    assert capsys.readouterr() == ('', 'GATE_HISTORY_UNAVAILABLE\n')


def test_saved_public_report_is_exactly_reproducible():
    result = subprocess.run([sys.executable, '-B', '-m', 'tools.data_audit.gate_history'],
                            capture_output=True, encoding='utf8', timeout=30)
    assert result.returncode == 0 and not result.stderr
    assert json.loads(result.stdout) == check.load_report()
    stored = Path(__file__).resolve().parents[2] / 'docs/research/2026-12-21-test-label-history.json'
    assert stored.read_text(encoding='utf8') == result.stdout
