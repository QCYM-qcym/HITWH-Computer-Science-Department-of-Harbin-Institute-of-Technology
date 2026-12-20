"""Checks on published clocks plus an independent artificial CSV and Q99 example."""
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path

import pytest

from tools.data_audit import gate_profile, gate_supply, gate_rate_windows as check


@pytest.fixture(scope='module')
def review():
    return check.load_report()


def test_checked_report_and_identity(review, capsys):
    assert review['gate'] == 'BLOCKED' and review['execution_permitted'] is False
    assert review['model_execution'] == review['formal_experiments'] == 'NOT_RUN'
    assert review['model_common_valid_minutes'] is review['alarm_change'] is None
    assert review['filter_executed'] is False and review['score_calibration'] == 'NOT_RUN'
    assert review['profile_sha256'] == gate_profile.REVIEWED_PROFILE_SHA256
    assert review['supply_sha256'] == gate_supply._DIGEST
    assert review['source_authentication'] == 'NOT_AUTHENTICATED'
    assert check.main([]) == 0
    raw = capsys.readouterr().out
    assert json.loads(raw) == review
    path = Path(__file__).resolve().parents[2] / 'docs/research/2026-12-21-unused-rates.json'
    assert raw == path.read_text(encoding='utf8')
    body = dict(review)
    digest = body.pop('report_sha256')
    assert sha256(json.dumps(body, sort_keys=True, separators=(',', ':')).encode()).hexdigest() == digest


def test_seven_segments_share_endpoints_and_keep_validity_separate(review):
    common = [150, 88, 148, 454, 475, 452, 450]
    assert [r['common'] for r in review['segments']] == common
    assert [r['current'] for r in review['segments']] == [0, 0, 3, 0, 1, 1, 0]
    assert [r['g12_valid_marked'] for r in review['segments']] == [0, 0, 2, 0, 0, 0, 0]
    cal = review['segments'][2]
    assert (cal['h15'], cal['h30'], cal['past30'], cal['past30_unmarked']) == (37, 51, 50, 48)
    assert cal['h30_by_count'] == {'0': 97, '1': 44, '2': 7}
    assert review['calibration_indices'] == [97, 127, 142]
    assert review['calibration_ranks'] == gate_supply._q99(148)
    assert review['test'] == dict(common=1831, current=2, h15=32, h30=62, past30=60, past30_unmarked=60)
    assert review['test_h30_high'] == {'P_U': 0, 'P_B': 0, 'P_A': 0}


def test_exhaustive_forward_intersection_is_independent_of_past_count_implementation(review):
    _, _, audit, _ = gate_profile.read_evidence()
    source = audit['actual_result']
    marks = gate_supply._minutes(source['all_column_filter_impact']['affected_intervals'])
    for name, pol in source['policies'].items():
        high = gate_supply._minutes(pol['high_completion']['high_intervals'])
        for row, actual in zip(pol['segments'], review['segments'], strict=True):
            axis = gate_supply._minutes(row['valid_intervals'], 30)
            for key, lo, hi in [('current', 0, 0), ('h15', 0, 15), ('h30', 0, 30), ('past30', 1, 30)]:
                touch = {t + timedelta(minutes=j) for t in marks for j in range(lo, hi+1)} & axis
                assert len(touch) == actual[key]
                if key == 'h30':
                    assert not touch & high and review['test_h30_high'][name] == 0
                    assert len(touch - marks) == actual['past30_unmarked']


def test_warmup_counts_only_inside_each_valid_run():
    start = datetime(2026, 1, 1)
    def t(i):
        return start + timedelta(minutes=i)

    intervals = gate_supply.payload._clock_intervals([t(i) for i in range(66) if i != 32])
    hits, counts = check._windows(intervals, {t(0), t(31), t(32), t(33)})
    assert hits == {t(30), t(31), t(63)}
    # Two windows end at 30 and 31. After the gap there are three more at 63, 64 and 65.
    assert counts == dict(common=5, current=1, h15=1, h30=3, past30=2, past30_unmarked=2,
                          h30_by_count={'0': 2, '1': 3})


@pytest.mark.parametrize('n,upper,expected', [(0, False, .14653), (1, False, .14653), (2, False, .14653),
                                              (3, False, .14653), (1, True, .14753), (2, True, .59956),
                                              (3, True, 1.)])
def test_abstract_unit_interval_example_has_both_constant_and_moving_quantiles(review, n, upper, expected):
    from traffic_anomaly.evaluation.calibration import calibrate
    x = [i / 1000 for i in range(1, review['calibration_ranks']['n'] + 1)]
    for j in review['calibration_indices'][:n]:
        x[j] = float(upper)
    # This is a constructed sequence, without a detector or any source features.
    assert calibrate(x) == pytest.approx(expected, abs=1e-12)


def test_extra_argument_and_resealed_drift_are_rejected(monkeypatch, review, capsys):
    assert check.main(['fake.csv']) == 2
    log = capsys.readouterr()
    assert log.err == 'GATE_RATE_WINDOWS_NO_ARGUMENTS_EXPECTED\n' and not log.out
    altered = dict(review, calibration_indices=[97, 127, 141])
    altered.pop('report_sha256')
    monkeypatch.setattr(check, '_report', lambda: altered)
    assert check.main([]) == 2
    log = capsys.readouterr()
    assert log.err == 'GATE_RATE_WINDOWS_UNAVAILABLE\n' and not log.out


def _artificial(mode):
    from tests.core.release_input_cases import make_config
    from tests.core.release_minute_package_cases import make_result
    from traffic_anomaly._release_minutes import ReleaseSegment
    from traffic_anomaly.release_inputs import prepare_release_inputs
    from traffic_anomaly.release_minute_contract import decode_release_minute_package, encode_release_minute_package

    epoch = datetime(2026, 1, 1)
    minute = timedelta(minutes=1)
    segments = (ReleaseSegment('first', 'train', epoch, epoch + 32 * minute),
                ReleaseSegment('second', 'calibration', epoch + 32 * minute, epoch + 210 * minute))
    # 32 training minutes. The next segment has 30 warm-up and 148 ready minutes.
    rows = []
    for i in range(210):
        count = 2 if mode.startswith('flat') else 1 + (i % 2)
        if i - 62 in {97, 127, 142} and not mode.endswith('omit'):
            count += 1
        for j in range(count):
            row = {'id': str(10*i+j), 'Timestamp': (epoch + i * minute).strftime('%Y-%m-%d %H:%M:%S.%f')}
            if i - 62 in {97, 127, 142} and j == count-1 and mode.endswith('flag'):
                row.update({'Flow Bytes/s': 'Infinity', 'Flow Packets/s': 'Infinity'})
            rows.append(row)
    raw = make_result((tuple(rows),), segments)
    package = decode_release_minute_package(dict(encode_release_minute_package(raw, segments)))
    return raw, prepare_release_inputs(package, make_config())


def _changed(a, b):
    return [i-62 for i, (x, y) in enumerate(zip(a, b, strict=True)) if x != y]


@pytest.mark.parametrize(('series', 'changed'), [('flat', (3, 3)), ('alternating', (21, 8))])
def test_presence_proves_neither_a_bad_feature_nor_a_changed_residual(series, changed):
    # Same rows with different unused values, then an artificial alternative
    # with one fewer record at each marked index, always leaving a nonempty bucket.
    original, a = _artificial(series + 'flag')
    clean, b = _artificial(series + 'finite')
    fewer, c = _artificial(series + 'omit')
    assert sum(t.unused_field_issue_records for t in original.bucket_counts) == 3
    assert not any(t.unused_field_issue_records for t in clean.bucket_counts)
    assert original.source_sha256 != clean.source_sha256
    assert original.values == clean.values and a.minutes == b.minutes
    assert a.preprocessing == b.preprocessing == c.preprocessing
    assert a.minutes.common_valid == c.minutes.common_valid
    assert sum(a.minutes.common_valid[32:]) == 148
    direct = _changed(original.values, fewer.values)
    assert direct == _changed(a.minutes.current_values, c.minutes.current_values) == [97, 127, 142]
    for h, total, left, right in zip((15, 30), changed, a.minutes.histories, c.minutes.histories, strict=True):
        indices = _changed(left.residual, right.residual)
        possible = {j for i in direct for j in range(i, min(148, i+h+1))}
        assert len(indices) == total and set(indices) <= possible
        assert _changed(a.joined(h), c.joined(h)) == sorted(set(direct) | set(indices))
