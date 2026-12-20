"""Pinned counters and invented buckets only. Never read a release package."""
from collections import Counter
from datetime import datetime, timedelta
from itertools import product

import pytest

from tests.core.release_minute_package_cases import make_result
from tools.data_audit import c17_g13u, gate_population, gate_population_cross, gate_population_mixed
from tools.data_audit import gate_population_zero as joint, gate_profile
from traffic_anomaly import release_minute_contract as codec
from traffic_anomaly._release_minutes import ReleaseSegment

_ERROR = '^GATE_POPULATION_ZERO_MISMATCH$'


def test_reviewed_segments_recover_two_explicit_zero_rows_only_on_friday():
    expected = ((120, 120, 0), (75, 74, 0), (106, 105, 0), (310, 310, 0),
                (318, 317, 0), (279, 278, 0), (294, 294, 2))
    assert joint.targets(gate_profile.read_evidence()) == expected


@pytest.mark.parametrize('case', ['prior', 'current', 'unsaturated', 'tainted', 'attempted',
                                  'ratio', 'ratio_count', 'bool', 'q', 'z', 'missing',
                                  'order', 'raw_category', 'channels', 'extra_invalid', 'unknown'])
def test_snapshot_premises_are_required(case):
    evidence = gate_profile.read_evidence()
    old, _, audit, _ = evidence
    result = audit['actual_result']
    prior = old['minute_audit']['conditional']['P_A']['segments'][-1]
    current = result['policies']['P_A']['segments'][-1]
    seq = result['unresolved']['segments']
    d = seq[-1]
    f = d['eligible_unresolved_record_fraction']
    if case == 'prior':
        prior['mixed'] -= 1
    elif case == 'current':
        current['attack_present'] -= 1
    elif case == 'unsaturated':
        current['mixed'] -= 1
        prior['mixed'] -= 1
    elif case == 'tainted':
        current['attack_present_unknown'] = 1
    elif case == 'attempted':
        prior['attempted'] -= 1
    elif case == 'ratio':
        f['linear_quantiles']['max'] = 1.0
    elif case == 'ratio_count':
        f['buckets'] -= 1
    elif case == 'bool':
        f['zero_denominator_minutes'] = False
    elif case == 'q':
        d['record_count'] += 1
    elif case == 'z':
        d['eligible_record_count'] -= 1
    elif case == 'missing':
        seq.pop()
    elif case == 'order':
        seq.reverse()
    elif case == 'raw_category':
        d['label_category_counts'][1]['attempted_category'] = '1'
    elif case == 'channels':
        result['record_channels']['segments'][1]['eligible_protocol_channels']['unresolved'] -= 1
    elif case == 'extra_invalid':
        prior['flow_reasons']['duplicate_record'] = 1
    else:
        result['label_anomalies'] = {'unknown': 1}
    with pytest.raises(ValueError, match=_ERROR):
        joint.targets(evidence)


@pytest.mark.parametrize('case', ['alternate_cause', 'wrong_segment', 'float_q', 'incomplete',
                                  'before_present_unknown', 'all_eligible_lost', 'empty_minute'])
def test_consistent_totals_do_not_replace_the_witness_premises(case):
    evidence = gate_profile.read_evidence()
    old, _, audit, _ = evidence
    current = audit['actual_result']
    slot = current['record_channels']['segments'][1]
    first = old['minute_audit']['conditional']['P_U']['segments'][1]
    later = current['policies']['P_U']['segments'][1]
    if case == 'alternate_cause':
        current['unresolved']['segments'][1]['excluded_reasons'] = {'duplicate_record': 1}
    elif case == 'wrong_segment':
        slot['id'] = 'calibration'
    elif case == 'float_q':
        slot['raw_protocol_channels']['unresolved'] *= 1.0
    elif case == 'incomplete':
        first['label_incomplete'] += 1
    elif case == 'before_present_unknown':
        first['attack_present_unknown'] += 1
    elif case == 'empty_minute':
        later['empty'] += 1
    else:
        first['eligible_completed_records'] = 0
        later['eligible_completed_records'] = 74
    with pytest.raises(ValueError, match=_ERROR):
        joint.targets(evidence)


def _direct(n, a, t, q, z, e):
    # Independent enumeration of the integer table. No formula for lower
    # or upper bounds and no use of the implementation's presence solver.
    out = set()
    if e <= z:
        return out

    def accepts(x, y, w):
        mixed = (bool(x and y), bool((x+w) and y), bool(x and (y+w)))
        present = (bool(a or y), bool(a or y), bool(a or y or w))
        return mixed == present

    for zero_n in range(n + 1):
        zero_a = q - zero_n
        if not 0 <= zero_a <= a:
            continue
        for kept_zero_n in range(zero_n + 1):
            kept_zero_a = z - kept_zero_n
            if not 0 <= kept_zero_a <= zero_a:
                continue
            for x, y in product(range(n-zero_n+1), range(a-zero_a+1)):
                w = e - z - x - y
                if not 0 <= w <= t or (e != n+a+t and (a or w)):
                    continue
                if accepts(x, y, w) and accepts(x+kept_zero_n, y+kept_zero_a, w):
                    out.add(zero_a)
    return out


def test_integer_projection_against_direct_assignments():
    cases = multiple = feasible = 0
    intervals = set()
    for n, a, t in product(range(6), repeat=3):
        size = n + a + t
        for q in range(size + 1):
            for z, e in product(range(q + 1), range(size + 1)):
                possible = _direct(n, a, t, q, z, e)
                bounds = joint._interval(n, a, t, q, z, e)
                estimated = set() if bounds is None else set(range(bounds[0], bounds[1]+1))
                assert estimated == possible
                cases += 1
                feasible += bool(possible)
                multiple += len(possible) > 1
                if possible:
                    intervals.add(bounds)
    assert (cases, feasible, multiple) == (99171, 1245, 384)
    assert len(intervals) == 15
    for (l, h), (p, q) in product(intervals, repeat=2):
        sums = {i + j for i in range(l, h+1) for j in range(p, q+1)}
        assert sums == set(range(l+p, h+q+1))


@pytest.mark.parametrize(('raw', 'answer'), [
    ((3, 0, 1, 1, 1, 3), (0, 0)),  # excluded T is possible
    ((2, 0, 2, 1, 1, 3), None),    # eligible T unavoidable
    ((3, 1, 0, 1, 1, 3), None),    # raw attack even if excluded
    ((4, 0, 0, 1, 0, 3), (0, 0)),  # excluded 0 can be benign
    ((2, 0, 0, 1, 1, 1), None),    # no eligible nonzero row
    ((0, 0, 0, 0, 0, 0), None),
    ((2499997, 3, 0, 2, 2, 2500000), (0, 2)),
])
def test_tainted_and_resource_edges(raw, answer):
    assert joint._interval(*raw) == answer


def _artificial(changed=False, friday=(), reject_last=False):
    groups = [[] for _ in range(5)]
    segments, specs, now, past = [], [], {}, {}
    origin = datetime(2026, 1, 1)
    minute = timedelta(minutes=1)
    for j, role in enumerate(('train', 'validation', 'calibration') + ('test',) * 4):
        start = origin + (40*j*minute if j < 3 else timedelta(days=j-2))
        part = ReleaseSegment(f'invented-{j}', role, start, start + 40*minute)
        segments.append(part)
        spec = dict(id=part.id, role=role, source_labels=Counter(), source_categories=Counter())
        specs.append(spec)
        for k in range(40):
            stamp = start + k*minute
            fresh = now[stamp] = c17_g13u._new_bucket(part.id)
            old = past[stamp] = c17_g13u._new_bucket(part.id)
            labels, zeros = 'N', 0
            if j == 3 and k in (2, 3):
                labels = 'NNT' if (k == 2) != changed else 'NTT'
                zeros = int(k == 2)
            if j == 6 and 30 <= k < 30 + len(friday):
                labels, zeros = friday[k-30]
            for pos, kind in enumerate(labels):
                zero = pos < zeros
                name = {'N': 'BENIGN', 'A': 'Portscan', 'T': 'Botnet - Attempted'}[kind]
                category = '0' if kind == 'T' else '-1'
                values = dict(id=str(j*10000+k*100+pos), Timestamp=stamp.strftime('%Y-%m-%d %H:%M:%S.%f'),
                              Protocol='0' if zero else '6', Label=name)
                values['Attempted Category'] = category
                tainted = reject_last and (j, k, pos) == (6, 30, len(labels)-1)
                if tainted:
                    values['Total Fwd Packet'] = '0.5'
                groups[max(0, j-2)].append(values)
                spec['source_labels'][name] += 1
                spec['source_categories'][category] += 1
                for slot in (fresh, old):
                    slot['raw'] += 1
                    slot['definite_attack'] |= kind == 'A'
                    if tainted or (zero and slot is old):
                        slot['tainted'] = True
                        continue
                    slot['n'] += 1
                    slot['attempted'] += kind == 'T'
                    slot['eligible_channels']['unresolved' if zero else 'tcp'] += 1
                    kinds = ('unknown', 'normal', 'attack') if kind == 'T' else (
                        ('normal',) * 3 if kind == 'N' else ('attack',) * 3)
                    for key, value in zip(c17_g13u.POLICIES, kinds, strict=True):
                        slot['policies'][key][value] += 1
    segments = tuple(segments)
    m = make_result(tuple(map(tuple, groups)), segments)
    packed = codec.decode_release_minute_package(dict(codec.encode_release_minute_package(m, segments)))
    current = {p: c17_g13u._policy_report(p, specs, now) for p in c17_g13u.POLICIES}
    historical = c17_g13u.payload._conditional_policy('P_A', specs, past)
    return packed.minutes, segments, current, historical


def _goals(q=0, k=0):
    return ((0, 0, 0),)*3 + ((1, 1, 0),) + ((0, 0, 0),)*2 + ((q, q, k),)


def test_same_g13u_summaries_different_legacy_mixture():
    first, parts, reports, old = _artificial()
    second, other, changed, past = _artificial(changed=True)
    assert parts == other and first.source_sha256 != second.source_sha256
    assert reports == changed
    assert gate_population._measure(first, parts) == gate_population._measure(second, other)
    assert gate_population_cross._measure(first, parts) == gate_population_cross._measure(second, other)
    for m in (first, second):
        assert gate_population_mixed.verify(m, parts, dict(policies=reports)) is None
    assert old['segments'][3]['mixed'] == 2 and past['segments'][3]['mixed'] == 1
    assert joint._verify(first, parts, _goals()) is None
    with pytest.raises(ValueError, match=_ERROR):
        joint._verify(second, parts, _goals())
    with pytest.raises(ValueError, match=_ERROR):
        joint.verify(first, parts, gate_profile.read_evidence())


@pytest.mark.parametrize(('friday', 'possible'), [
    ((('AANA', 2),), True),                  # both together
    ((('ANA', 1), ('ANA', 1)), True),        # split between buckets
    ((('ANNA', 1), ('NNAN', 1)), False),     # at most one
    ((('AANA', 2), ('ANA', 1)), False),      # at least three
])
def test_two_portscan_total_not_locations(friday, possible):
    m, segments, _, _ = _artificial(friday=friday)
    q = sum(n for _, n in friday)
    if possible:
        assert joint._verify(m, segments, _goals(q, 2)) is None
    else:
        with pytest.raises(ValueError, match=_ERROR):
            joint._verify(m, segments, _goals(q, 2))


def test_the_same_pair_of_buckets_allows_both_coincident_and_separate_assignments():
    # Each bucket permits k=0,1,2. The two-bucket total can be two via any
    # of the three splits. No position is asserted or returned by the verifier.
    assert joint._interval(3, 3, 0, 2, 2, 6) == (0, 2)
    m, segments, _, _ = _artificial(friday=(('ANANAN', 2), ('ANANAN', 2)))
    assert joint._verify(m, segments, _goals(4, 2)) is None
    with pytest.raises(ValueError, match=_ERROR):
        joint._verify(m, segments, _goals(3, 2))
    with pytest.raises(ValueError, match=_ERROR):
        joint._verify(m, segments, _goals(4, 2)[:-1])


@pytest.mark.parametrize(('labels', 'fits'), [('NNT', True), ('NTT', False), ('NNA', False)])
def test_tainted_axis_preserves_eligible_nonzero_normal_constraint(labels, fits):
    m, parts, _, _ = _artificial(friday=((labels, 1),), reject_last=True)
    bucket = m.bucket_counts[-10]
    assert not m.source_valid[-10] and bucket.eligible_records == 2
    if fits:
        assert joint._verify(m, parts, _goals(1, 0)) is None
    else:
        with pytest.raises(ValueError, match=_ERROR):
            joint._verify(m, parts, _goals(1, 0))
