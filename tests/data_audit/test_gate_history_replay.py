"""Only invented source minutes. No fitting or access to source files."""
from dataclasses import replace

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
import pytest

from tests.core.release_input_cases import make_upstream
from tests.data_audit.test_gate_population import _artificial_population
from tools.data_audit import gate_history_replay as replay, gate_population


def _oracle(minutes, segment_id, column):
    # Independent window convention: 30 past minutes on the left, current
    # endpoint on the right. Restrict the axis by segment before slicing.
    selection = np.asarray(minutes.segment_ids) == segment_id
    valid = np.asarray(minutes.source_valid)[selection]
    normal = np.asarray(minutes.label_kinds)[selection, column] == 'normal'
    windows = sliding_window_view(normal, 31)
    current = windows[sliding_window_view(valid, 31).all(axis=1) & windows[:, -1]]
    near = ~current[:, 15:30].all(axis=1)
    far = ~current[:, :15].all(axis=1)
    return dict(id=segment_id, current=len(current), full=int((~near & ~far).sum()),
                affected=int((near | far).sum()), near=int(near.sum()), far_only=int((~near & far).sum()))


@pytest.mark.parametrize('position,expected', [
    # current, full, affected, near, far_only for the final test segment
    (0, (10, 9, 1, 0, 1)), (8, (10, 1, 9, 0, 9)), (9, (10, 0, 10, 0, 10)),
    (14, (10, 0, 10, 0, 10)), (15, (10, 0, 10, 1, 9)), (23, (10, 0, 10, 9, 1)),
    (24, (10, 0, 10, 10, 0)), (29, (10, 0, 10, 10, 0)),
    (30, (9, 0, 9, 9, 0)), (39, (9, 9, 0, 0, 0)),
])
def test_attempted_keeps_common_endpoints_and_changes_only_label_diagnostics(position, expected):
    minutes, segments, reference = _artificial_population(extra_attempted=(6, position, 0))
    projection = gate_population._measure(minutes, segments)
    gate_population._compare(projection, reference)
    report = replay.measure(minutes, segments)
    assert list(report) == ['P_U', 'P_B', 'P_A']
    for column, (policy, rows) in enumerate(report.items()):
        test = [s for s in projection['policies'][policy]['segments'] if s['role'] == 'test']
        assert len(rows) == len(test) == 4
        for row, segment in zip(rows, test, strict=True):
            assert row == _oracle(minutes, segment['id'], column)
            assert all(type(n) is int for k, n in row.items() if k != 'id')
            assert row['current'] == segment['common_label_counts']['normal'] == segment['eligible_normal_supply']
            assert row['full'] == segment['common_normal']
            assert row['current'] - row['full'] == row['affected'] == row['near'] + row['far_only']
        assert tuple(rows[-1][k] for k in ('current', 'full', 'affected', 'near', 'far_only')) == (
            (10, 10, 0, 0, 0) if policy == 'P_B' else expected)


def test_near_and_far_overlap_counts_once_and_does_not_filter_past_labels():
    raw = make_upstream(lengths=(40,), roles=('test',),
                        label_overrides={9: ('attack',) * 3, 23: ('unknown',) * 3})
    for rows in replay.measure(raw.minutes, raw.segments).values():
        # Both past halves have non-normal labels at endpoints 30..38.
        # At 39 the earlier half contains both, but the nearer half is clear.
        assert rows == [dict(id='artificial-0', current=10, full=0, affected=10, near=9, far_only=1)]


def test_contiguous_segments_reset_history_and_invalid_minutes_restart_warmup():
    raw = make_upstream(lengths=(31, 30, 40), roles=('test',) * 3, continuous=True,
                        label_overrides={29: ('attack',) * 3, 65: ('unknown',) * 3}, invalid_indices=(66,))
    for rows in replay.measure(raw.minutes, raw.segments).values():
        assert rows == [
            dict(id='artificial-0', current=1, full=0, affected=1, near=1, far_only=0),
            dict(id='artificial-1', current=0, full=0, affected=0, near=0, far_only=0),
            dict(id='artificial-2', current=4, full=4, affected=0, near=0, far_only=0),
        ]


def test_no_test_segments_and_no_normal_endpoints_are_distinct():
    train = make_upstream(lengths=(31,), roles=('train',))
    assert replay.measure(train.minutes, train.segments) == dict(P_U=[], P_B=[], P_A=[])
    test = make_upstream(lengths=(31,), roles=('test',), label_overrides={30: ('attack',) * 3})
    for rows in replay.measure(test.minutes, test.segments).values():
        assert rows == [dict(id='artificial-0', current=0, full=0, affected=0, near=0, far_only=0)]


def test_read_only_replay_keeps_tainted_buckets_outside_common_history(monkeypatch):
    from traffic_anomaly import release_inputs, release_minute_contract as codec

    minutes, segments, _ = _artificial_population(tainted=True, extra_attempted=(6, 29, 0))
    original = codec.encode_release_minute_package(minutes, segments)
    monkeypatch.setattr(release_inputs, 'prepare_release_inputs', lambda *a: pytest.fail('unexpected preparation'))
    first = replay.measure(minutes, segments)
    assert first['P_U'][-1] == dict(id='invented-6', current=2, full=0, affected=2, near=2, far_only=0)
    assert first['P_B'][-1] == dict(id='invented-6', current=2, full=2, affected=0, near=0, far_only=0)
    assert first == replay.measure(minutes, segments)
    assert original == codec.encode_release_minute_package(minutes, segments)


def test_rejects_invalid_codec_inputs_before_checking_history(monkeypatch):
    from traffic_anomaly import release_inputs

    raw = make_upstream()
    m = raw.minutes
    labels = (('attack',) * 3, *m.label_kinds[1:])
    monkeypatch.setattr(release_inputs, '_eligible', lambda *a: pytest.fail('bad package reached replay'))
    for minutes, segments in ((replace(m, raw_records=1), raw.segments),
                             (replace(m, label_kinds=labels), raw.segments),
                             (m, raw.segments[::-1]), (m, None), ('private', raw.segments)):
        with pytest.raises(ValueError, match='^HISTORY_REPLAY_MISMATCH$') as exc:
            replay.measure(minutes, segments)
        assert exc.value.__suppress_context__
