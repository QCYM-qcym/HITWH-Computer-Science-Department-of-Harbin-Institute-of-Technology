"""Only invented full91 rows and committed aggregate reports."""
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from tests.core.release_minute_package_cases import make_result
from tests.data_audit.test_gate_population import _artificial_population
from tools.data_audit import gate_cross, gate_population, gate_profile
from tools.data_audit import gate_population_cross as cross
from traffic_anomaly import release_minute_contract as codec
from traffic_anomaly._release_minutes import ReleaseSegment

_ERROR = '^GATE_POPULATION_CROSS_MISMATCH$'


def _sealed(minutes, segments):
    return codec.decode_release_minute_package(dict(codec.encode_release_minute_package(minutes, segments)))


def _warm_swap():
    roles = ('train', 'validation', 'calibration', 'test', 'test', 'test', 'test')
    start = datetime(2026, 1, 1)
    step = timedelta(minutes=40)
    segments = tuple(ReleaseSegment(f'invented-{j}', role, start + j * step, start + (j+1) * step)
                     for j, role in enumerate(roles))
    groups = [[] for _ in range(5)]
    for j, segment in enumerate(segments):
        for k in range(40):
            stamp = segment.start + timedelta(minutes=k)
            for n in range(2):
                row = dict(id=str(j*100 + k*2 + n), Timestamp=stamp.strftime('%Y-%m-%d %H:%M:%S.%f'))
                if (j, k, n) == (3, 2, 0):
                    row['Protocol'] = '0'
                if j == 3 and k in (2, 5) and n == 1:
                    row['Label'] = 'Portscan'
                groups[max(0, j-2)].append(row)
    base = make_result(tuple(map(tuple, groups)), segments)
    buckets, labels = list(base.bucket_counts), list(base.label_kinds)
    for i, j in ((122, 123), (123, 122)):
        buckets[i] = replace(buckets[i], label_kind_counts=base.bucket_counts[j].label_kind_counts,
                             definite_attack_present=base.bucket_counts[j].definite_attack_present)
        labels[i] = base.label_kinds[j]
    moved = replace(base, bucket_counts=tuple(buckets), label_kinds=tuple(labels))
    return _sealed(base, segments), _sealed(moved, segments)


def test_same_mixed_counts_and_source_trajectory_can_hide_changed_old_valid_labels():
    a, b = _warm_swap()
    assert a.identity != b.identity
    assert gate_population._measure(a.minutes, a.segments) == gate_population._measure(b.minutes, b.segments)
    original, moved = (cross._measure(p.minutes, p.segments) for p in (a, b))
    assert original[0]['valid_occupied'] == [0, 1, 0, 0]
    assert moved[0]['valid_occupied'] == [1, 0, 0, 0]
    assert original[0]['warm'] == [0, 1, 0, 0, 9, 9]
    assert moved[0]['warm'] == [1, 0, 0, 0, 9, 9]
    assert original[0]['common_occupied'] == moved[0]['common_occupied'] == [0]*4
    assert original[1:] == moved[1:]

    # Here G12 accepts the valid buckets without a protocol-0 record.
    def legacy_attacks(m):
        return sum(m.source_valid[i] and m.label_kinds[i][0] == 'attack' and not m.values[i][8]
                   for i in range(120, 160))

    assert (legacy_attacks(a.minutes), legacy_attacks(b.minutes)) == (1, 2)
    reference = dict(days=[dict(day=r['day'], valid_occupied=r['valid_occupied'],
                                common_occupied=[r['common_occupied']], warm_options=[r['warm'] + [1]])
                           for r in original], warm_normal_occupied=0, warm_attempted_only_occupied=0,
                     common_occupied=[[0]*4], pu_pairs=[[0, 0]])
    cross._compare(original, reference)
    with pytest.raises(ValueError, match=_ERROR):
        cross._compare(moved, reference)


@pytest.mark.parametrize(('index', 'clean'), [(0, 14), (14, 0), (15, 0), (29, 14), (30, 15)])
def test_artificial_gap_and_attempted_on_block_edges(index, clean):
    m, segments, _ = _artificial_population(extra_attempted=(6, index, 0))
    package = _sealed(m, segments)
    rows = cross._measure(package.minutes, segments)
    assert [r['valid_occupied'] for r in rows] == [
        [1, 0, 1, 0], [2, 0, 0, 0], [1, 0, 0, 1], [2, 0, 0, 0]]
    assert rows[1]['common_occupied'] == [0]*4
    assert [r['warm'] for r in rows] == [
        [0, 0, 0, 0, 15, 15], [2, 0, 0, 0, 15, 15],
        [0, 0, 0, 0, 15, 15], [0, 0, 0, 0, clean, 15]]


def test_fabricated_sources_cannot_satisfy_the_reviewed_dates():
    m, segments, _ = _artificial_population()
    with pytest.raises(ValueError, match=_ERROR):
        cross.verify(m, segments, gate_profile.REVIEWED_PROFILE_SHA256)


def test_invalid_occupied_buckets_dont_enter_any_class_or_history():
    m, segments, _ = _artificial_population(tainted=True)
    row = cross._measure(m, segments)[-1]
    assert row['valid_occupied'] == row['common_occupied'] == [0]*4
    assert row['warm'] == [0, 0, 0, 0, 15, 15]


@pytest.fixture(scope='module')
def report():
    return gate_cross.load_report()


def _scenario(report, tuesday=0, thursday=0):
    rows = []
    for day, choice in zip(report['days'], (tuesday, 0, thursday, 0), strict=True):
        warm = day['warm_options'][choice][:6]
        occupied = day['valid_occupied'][:]
        common = [a - b for a, b in zip(occupied, warm[:4], strict=True)]
        rows.append(dict(day=day['day'], valid_occupied=occupied, common_occupied=common, warm=warm))
    return rows


@pytest.mark.parametrize('tue', range(3))
@pytest.mark.parametrize('thu', range(3))
def test_no_author_clock_assumption_and_no_unique_split(report, tue, thu):
    cross._compare(_scenario(report, tue, thu), report)


@pytest.mark.parametrize('change', ['order', 'missing', 'boolean', 'float', 'common', 'warm',
                                    'unpaired', 'totals', 'attempted', 'normal'])
def test_mismatched_axes_and_marginals_fail_closed(report, change):
    rows, expected = _scenario(report), deepcopy(report)
    if change == 'order':
        rows.reverse()
    elif change == 'missing':
        rows.pop()
    elif change == 'boolean':
        rows[0]['valid_occupied'][2] = True
    elif change == 'float':
        rows[2]['warm'][5] = 0.0
    elif change == 'common':
        rows[0]['common_occupied'] = expected['days'][0]['common_occupied'][0]
    elif change == 'warm':
        rows[2]['warm'][5] = 3
    elif change == 'unpaired':
        expected['pu_pairs'] = [[133, 233], [134, 232], [135, 234]]
    elif change == 'totals':
        expected['common_occupied'].pop()
    elif change == 'attempted':
        expected['warm_attempted_only_occupied'] = 0
    else:
        expected['warm_normal_occupied'] = 58
    with pytest.raises(ValueError, match=_ERROR):
        cross._compare(rows, expected)


@pytest.mark.parametrize('field', ['profile_sha256', 'report_sha256', 'class_order', 'warm_columns', 'pu_order'])
def test_fixed_identity_required_even_when_measured_counts_fit(report, monkeypatch, field):
    fake = dict(report, **{field: None})
    monkeypatch.setattr(gate_cross, 'load_report', lambda: fake)
    monkeypatch.setattr(cross, '_measure', lambda m, s: _scenario(report))
    with pytest.raises(ValueError, match=_ERROR):
        cross.verify(None, None, gate_profile.REVIEWED_PROFILE_SHA256)
