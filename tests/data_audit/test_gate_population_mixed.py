"""Use only invented records and the historical report writer."""
from copy import deepcopy
from dataclasses import replace
from itertools import product

import pytest

from tests.data_audit.test_gate_population import _artificial_population
from tools.data_audit import gate_population, gate_population_mixed as mixed
from traffic_anomaly import release_minute_contract as codec

_ERROR = '^GATE_POPULATION_MIXED_MISMATCH$'


def test_same_day_shift_preserves_original_projection_but_changes_mixed():
    original, segments, ref = _artificial_population(mixed=True, extra_attempted=(3, 34, 0))
    buckets = list(original.bucket_counts)
    for i, n, t in ((152, 2, 1), (154, 0, 2)):
        counts = ((n, 0, t), (n + t, 0, 0), (n, t, 0))
        buckets[i] = replace(buckets[i], label_kind_counts=counts)
    moved = replace(original, bucket_counts=tuple(buckets))
    assert original.label_kinds == moved.label_kinds and original.source_sha256 == moved.source_sha256
    assert codec.encode_release_minute_package(original, segments) != codec.encode_release_minute_package(moved, segments)
    assert gate_population._measure(original, segments) == gate_population._measure(moved, segments)
    assert ref['policies']['P_A']['segments'][3]['mixed'] == 2
    assert mixed.verify(original, segments, ref) is None
    with pytest.raises(ValueError, match=_ERROR):
        mixed.verify(moved, segments, ref)
    ref['policies']['P_A']['segments'][3]['mixed'] = 1
    assert mixed.verify(moved, segments, ref) is None


@pytest.mark.parametrize('extra', [None, (6, 32, 1), (6, 32, 2), (6, 34, 0)])
def test_partial_and_fully_excluded_attempted_rows(extra):
    case = _artificial_population(mixed=True, tainted=True, extra_attempted=extra)
    assert mixed.verify(*case) is None


def test_small_bruteforce_including_eligible_attempts_with_raw_attacks():
    for raw in product(range(4), repeat=3):
        for eligible in range(sum(raw) + 1):
            expected = set()
            for n, a, t in product(*(range(limit + 1) for limit in raw)):
                if n + a + t == eligible:
                    expected.add((int(n * a > 0), int((n + t) * a > 0), int(n * (a + t) > 0),
                                  int(t > 0), int(t > 0 and raw[1] == 0)))
            assert mixed._options(raw, eligible) == expected
    assert len(mixed._options((800000, 800000, 800000), 1200000)) <= 8


def test_joint_counts_not_independent_ranges():
    choices = mixed._options((1, 1, 1), 2)
    assert {v[:4] for v in choices} == {(0, 0, 1, 1), (0, 1, 0, 1), (1, 1, 1, 0)}
    zero = (0,) * 5
    assert all(0 in axis for axis in zip(*choices))
    assert not mixed._fits([choices], zero)
    for a, b in product(choices, repeat=2):
        assert mixed._fits([choices, choices], tuple(i + j for i, j in zip(a, b, strict=True)))
    with pytest.raises(ValueError, match=_ERROR):
        mixed._fits([choices] * (mixed._MAX_AMBIGUOUS + 1), zero)


def test_joint_limits_stop_before_large_products(monkeypatch):
    choices = mixed._options((1, 1, 1), 2)
    monkeypatch.setattr(mixed, '_MAX_STATES', 2)
    with pytest.raises(ValueError, match=_ERROR):
        mixed._fits([choices], (1,) * 5)


def test_verified_axis_incompatible_totals_and_three_possible_answers():
    m, segments, ref = _artificial_population(mixed=True, tainted=True)
    # Same three raw rows, one rejected. Change an invented normal row to
    # an explicit attack in the last segment and update ALL raw margins.
    buckets = list(m.bucket_counts)
    assert buckets[272].label_kind_counts[0] == (2, 0, 1)
    buckets[272] = replace(buckets[272], definite_attack_present=True,
                           label_kind_counts=((1, 1, 1), (2, 1, 0), (1, 2, 0)))
    totals = tuple((n - 1, a + 1, t) for n, a, t in m.label_kind_counts)
    m = replace(m, bucket_counts=tuple(buckets), label_kind_counts=totals)
    packed = dict(codec.encode_release_minute_package(m, segments))
    m = codec.decode_release_minute_package(packed).minutes
    for policy in ref['policies'].values():
        row = policy['segments'][-1]
        row['source_labels']['BENIGN'] -= 1
        row['source_labels']['Portscan'] = 1
        for entry in (row, policy['days'][-1]):
            # A raw attack affects presence even when the attack is excluded.
            entry.update(attack_present=1, attack_present_unknown=1)
    gate_population._compare(gate_population._measure(m, segments), ref)
    for u, b, a, t in product((0, 1), repeat=4):
        for name, mixed_count in zip(('P_U', 'P_B', 'P_A'), (u, b, a), strict=True):
            ref['policies'][name]['segments'][-1].update(
                mixed=mixed_count, attempted=t, label_incomplete=t if name == 'P_U' else 0)
        if (u, b, a, t) in {(0, 0, 1, 1), (0, 1, 0, 1), (1, 1, 1, 0)}:
            assert mixed.verify(m, segments, ref) is None
        else:
            with pytest.raises(ValueError, match=_ERROR):
                mixed.verify(m, segments, ref)


def test_per_policy_presence_must_match_eligible_attempts_jointly():
    m, segments, ref = _artificial_population(mixed=True, tainted=True)
    assert mixed.verify(m, segments, ref) is None
    # Only (eligible count 2, raw 2N + 1T) is ambiguous here. Accepting
    # its N+T branch must also add exactly one P_A attack in an unknown bucket.
    for name, policy in ref['policies'].items():
        policy['segments'][-1].update(attempted=1, mixed=int(name == 'P_A'),
                                     label_incomplete=int(name == 'P_U'))
    with pytest.raises(ValueError, match=_ERROR):
        mixed.verify(m, segments, ref)
    a = ref['policies']['P_A']
    for entry in (a['segments'][-1], a['days'][-1]):
        entry.update(attack_present=1, attack_present_unknown=1)
    assert mixed.verify(m, segments, ref) is None


@pytest.fixture(scope='module')
def partial():
    return _artificial_population(mixed=True, tainted=True, extra_attempted=(6, 32, 1))


@pytest.mark.parametrize('key', ['mixed', 'attempted', 'attack_present', 'attack_present_unknown',
                                 'attack_excluded_by_attempted', 'empty', 'label_incomplete'])
@pytest.mark.parametrize('policy', ['P_U', 'P_B', 'P_A'])
def test_each_published_segment_field_is_bound(partial, key, policy):
    m, segments, source = partial
    ref = deepcopy(source)
    ref['policies'][policy]['segments'][-1][key] += 1
    with pytest.raises(ValueError, match=_ERROR):
        mixed.verify(m, segments, ref)


@pytest.mark.parametrize('case', ['day', 'bool', 'order', 'definite', 'attempted', 'anomaly', 'missing'])
def test_identity_and_strict_types(partial, case):
    m, segments, source = partial
    ref = deepcopy(source)
    row = ref['policies']['P_U']
    if case == 'day':
        row['days'][-1]['attack_present_unknown'] += 1
    elif case == 'bool':
        row['segments'][-1]['mixed'] = False
    elif case == 'order':
        row['segments'].reverse()
    elif case == 'anomaly':
        ref['label_anomalies'] = {'unknown': 1}
    elif case == 'missing':
        del row['segments'][-1]['mixed']
    else:
        buckets = list(m.bucket_counts)
        key = 'attempted_present' if case == 'attempted' else 'definite_attack_present'
        buckets[0] = replace(buckets[0], **{key: True})
        m = replace(m, bucket_counts=tuple(buckets))
        codec.encode_release_minute_package(m, segments)
    with pytest.raises(ValueError, match=_ERROR):
        mixed.verify(m, segments, ref)
