"""Aggregate-only cross-check. The optimizer is a test oracle, not a pipeline dependency."""
from copy import deepcopy
from hashlib import sha256
import json
import subprocess
import sys

import numpy as np
import pytest

from tools.data_audit import gate_profile, gate_supply, gate_unresolved as check


@pytest.fixture(scope='module')
def report():
    return check.load_report()


def test_overlap_report_has_no_execution_or_per_record_claim(report):
    assert report['gate'] == 'BLOCKED' and report['execution_permitted'] is False
    assert report['model_common_valid_minutes'] is None
    assert report['model_execution'] == report['formal_experiments'] == 'NOT_RUN'
    assert report['source_authentication'] == 'NOT_AUTHENTICATED'
    assert report['profile_sha256'] == gate_profile.REVIEWED_PROFILE_SHA256
    assert report['supply_sha256'] == gate_supply._DIGEST
    body = report.copy()
    fingerprint = body.pop('report_sha256')
    encoded = json.dumps(body, allow_nan=False, separators=(',', ':'), sort_keys=True).encode()
    assert sha256(encoded).hexdigest() == fingerprint == check.REVIEWED_SHA256
    assert len(encoded) < 32768
    assert all(word not in encoded for word in (b'occupied_intervals', b'high_intervals', b'csv_path', b'raw_values'))
    assert report['view'] == dict(test_common=1831, test_occupied=987, past_15=[6, 11], past_30=[14, 19],
        policies={policy: dict(high=high, high_occupied=occupied, ordinary=other, ordinary_occupied=hits,
                              high_clear=high-occupied, high_clear_with_prior=high-occupied)
                  for policy, high, occupied, other, hits in (
                      ('P_U', 27, 18, 1101, 602), ('P_B', 33, 20, 1388, 757), ('P_A', 27, 18, 1101, 602))})
    assert report['composition']['attack_occupied'] == dict(P_U=None, P_B=210, P_A=367)
    assert report['composition']['unknown_occupied'] == dict(P_U=None, P_B=0, P_A=0)
    assert report['composition']['pu_attack_or_unknown_occupied'] == 367
    assert report['composition']['added_normal_occupied'] == 157
    assert report['composition']['added_high_normal_occupied'] == 2


def test_preparation_and_source_gate_are_unchanged(report):
    supply = gate_supply.load_supply()
    occ = report['occupancy']
    # Independent consistency across policy names, not the order of JSON members.
    assert occ['total']['eligible_occupied'] - occ['total']['current']['occupied'] == 7
    for key, group in occ['policies'].items():
        days = supply['policies'][key]['days']
        for raw, row, high in zip(occ['segments'][3:], days, group['days'], strict=True):
            assert raw['day'] == row['day'] == high['day']
            assert raw['h30']['total'] == row['common']
            assert high['high'] == row['high_normal']
            assert high['high_clear_with_past30'] == high['high'] - high['high_occupied']
    assert report['physical_protocol'] == 'UNRESOLVED'
    assert report['scope'] == 'PUBLISHED_MINUTE_AGGREGATES_ONLY'


def test_extreme_allocations_only_prove_consistency_with_margins(report):
    # Unknown per-day joint counts. Each row is partitioned into normal,
    # Attempted alone, unambiguous attack, and attack plus Attempted.
    from scipy.optimize import Bounds, LinearConstraint, milp

    totals = np.array([[335, 0, 113, 6], [389, 6, 32, 48], [337, 11, 54, 50], [67, 276, 67, 40]])
    high = np.array([[9, 0, 0, 0], [13, 0, 0, 0], [3, 0, 0, 0], [2, 6, 0, 0]])
    hits = np.array([[7, 0, 0, 0], [8, 0, 0, 0], [2, 0, 0, 0], [1, 2, 0, 0]])
    low, upper = hits.ravel(), (totals - high + hits).ravel()
    # Four daily occupied totals and two whole-period normal groups.
    a = np.vstack([np.kron(np.eye(4), np.ones(4)), np.tile(np.eye(4), (1, 4))[:2]])
    b = np.array([249, 264, 234, 240, 620, 157])
    ranges = report['composition']['pu_aggregate_bounds']
    assert ranges == {'attack': [66, 210], 'unknown': [157, 301]}
    for kind, columns in [('attack', [0, 0, 1, 0]), ('unknown', [0, 1, 0, 1])]:
        target = np.tile(columns, 4)
        values = []
        for direction in (1, -1):
            solution = milp(direction * target, integrality=np.ones(16), bounds=Bounds(low, upper),
                            constraints=LinearConstraint(a, b, b))
            assert solution.success and solution.mip_gap < 1e-9
            x = np.rint(solution.x).astype(int)
            assert np.all((low <= x) & (x <= upper))
            np.testing.assert_array_equal(a @ x, b)
            assert direction * solution.fun == pytest.approx(target @ x)
            values.append(int(target @ x))
        assert values == ranges[kind]


@pytest.mark.parametrize('field,value', [
    ('normal_occupied', 621), ('ordinary_occupied', 602.0),
    ('high_clear_with_past30', 8), ('high_occupied', True),
])
def test_shifted_or_mistyped_counts_cannot_be_reissued(monkeypatch, report, field, value):
    result = deepcopy(report['occupancy'])
    result['policies']['P_U'][field] = value
    monkeypatch.setattr(check.gate_occupancy, 'summarize', lambda *args: result)
    with pytest.raises(ValueError, match='^GATE_UNRESOLVED_UNAVAILABLE$'):
        check.load_report()


def test_aggregate_only_cli_rejects_arguments_and_stale_profiles(monkeypatch, capsys):
    def fail():
        raise OSError('private-example')

    monkeypatch.setattr(gate_profile, 'report_and_evidence', fail)
    assert check.main(['--input', 'private-example']) == 2
    assert capsys.readouterr() == ('', 'GATE_UNRESOLVED_NO_ARGUMENTS_EXPECTED\n')
    assert check.main([]) == 2
    assert capsys.readouterr() == ('', 'GATE_UNRESOLVED_UNAVAILABLE\n')


def test_refuse_rehashed_unreviewed_profile_before_counting(monkeypatch):
    profile, evidence = gate_profile.report_and_evidence()
    profile['execution_permitted'] = True
    profile.pop('profile_sha256')
    profile['profile_sha256'] = gate_profile._profile_digest(profile)
    monkeypatch.setattr(gate_profile, 'report_and_evidence', lambda: (profile, evidence))
    monkeypatch.setattr(check.gate_occupancy, 'summarize', lambda *a: pytest.fail('unexpected projection'))
    with pytest.raises(ValueError, match='^GATE_UNRESOLVED_UNAVAILABLE$'):
        check.load_report()


def test_global_occupation_at_invalid_first_minute_still_belongs_to_its_segment(monkeypatch):
    # All counts, all valid-window profiles and the seven segment reports stay
    # unchanged. The global raw hit is moved from outside into an invalid bucket.
    from datetime import datetime
    profile, evidence = gate_profile.report_and_evidence()
    diag = evidence[2]['actual_result']['unresolved']['all_source']
    times = gate_supply._minutes(diag['occupied_intervals'])
    times.remove(datetime(2017, 7, 3, 19, 57))
    times.add(datetime(2017, 7, 3, 16, 56))
    diag['occupied_intervals'] = gate_supply.payload._clock_intervals(times)
    monkeypatch.setattr(gate_profile, 'report_and_evidence', lambda: (profile, evidence))
    with pytest.raises(ValueError, match='^GATE_UNRESOLVED_UNAVAILABLE$'):
        check.load_report()


def test_cli_matches_the_reviewed_snapshot(report):
    result = subprocess.run([sys.executable, '-B', '-m', 'tools.data_audit.gate_unresolved'],
        capture_output=True, encoding='utf8', timeout=30)
    assert result.returncode == 0 and result.stderr == ''
    assert json.loads(result.stdout) == report
    from pathlib import Path
    snapshot = Path(__file__).resolve().parents[2] / 'docs/research/2026-12-21-unresolved-occupancy.json'
    assert snapshot.read_bytes().replace(b'\r\n', b'\n') == result.stdout.encode('utf8')
