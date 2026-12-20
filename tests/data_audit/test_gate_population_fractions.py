"""Invented full91 buckets. No archive, external files or model operations."""
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta
from math import inf, nextafter

import pytest

from tests.core.release_minute_package_cases import make_result
from tests.data_audit.test_gate_population import _artificial_population
from tools.data_audit import c17_g13u, gate_population as population, gate_population_cross
from traffic_anomaly import release_minute_contract as codec
from traffic_anomaly._release_minutes import ReleaseSegment

_RAW = 'unresolved_record_fraction'
_ELIGIBLE = 'eligible_unresolved_record_fraction'
_ERROR = '^GATE_POPULATION_MISMATCH$'


def _example(change=None):
    # Two occupied minutes 30 minutes apart straddle the hour. Keep every
    # testing count below the train threshold, including the altered buckets.
    start = datetime(2026, 1, 1, 0, 30)
    segments, sources = [], [[] for _ in range(5)]
    for j, role in enumerate(('train', 'validation', 'calibration') + ('test',) * 4):
        t = start + (timedelta(minutes=j*40) if j < 3 else timedelta(days=j-2))
        segments.append(ReleaseSegment(f'example-{j}', role, t, t + timedelta(minutes=40)))
        for k in range(40):
            n = 6 if j == 0 else 4
            z = {2: 1, 32: 2}.get(k, 0) if j == 3 else 0
            if z and change == 'hours':
                z = 3 - z
            if j == 3 and change == 'fraction':
                n += {3: 1, 32: -1}.get(k, 0)
            stamp = (t + timedelta(minutes=k)).strftime('%Y-%m-%d %H:%M:%S.%f')
            for i in range(n):
                sources[max(0, j-2)].append(dict(id=str(j*10000 + k*100 + i), Timestamp=stamp,
                                                 Protocol='0' if i < z else '6'))
    return make_result(tuple(map(tuple, sources)), tuple(segments)), tuple(segments)


def _sealed(m, segments):
    return codec.decode_release_minute_package(dict(codec.encode_release_minute_package(m, segments)))


def _reference(observed):
    # Complete the all-BENIGN artificial reference with the record marginals
    # and empty issue lists required by the existing comparison.
    source = deepcopy(observed)
    empty = c17_g13u.payload._filter_impact({}, ())
    source['all_column_filter_impact'] = empty
    for policy in source['policies'].values():
        for row, counts in zip(policy['segments'], source['record_channels']['segments'], strict=True):
            n = counts['raw_completed_records']
            row.update(raw_completed_records=n, source_labels={'BENIGN': n}, source_attempted_categories={'-1': n},
                       all_column_filter_impact=empty)
    return source


@pytest.fixture(scope='module')
def baseline():
    return _sealed(*_example())


@pytest.mark.parametrize('change', ['hours', 'fraction'])
def test_same_occupancy_histograms_and_label_history_do_not_fix_the_distribution(baseline, change):
    m, segments = _example(change)
    changed = _sealed(replace(m, source_bytes=baseline.minutes.source_bytes,
                              source_sha256=baseline.minutes.source_sha256), segments)
    assert baseline.identity != changed.identity
    assert (gate_population_cross._measure(baseline.minutes, segments)
            == gate_population_cross._measure(changed.minutes, segments))
    before, after = (population._measure(p.minutes, segments) for p in (baseline, changed))
    reference = _reference(before)
    population._compare(before, reference)
    with pytest.raises(ValueError, match=_ERROR):
        population._compare(after, reference)
    a, b = (x['unresolved']['segments'][3] for x in (before, after))
    if change == 'hours':
        assert a.pop('original_source_clock_hour_counts') == {'0': 1, '1': 2}
        assert b.pop('original_source_clock_hour_counts') == {'0': 2, '1': 1}
    else:
        for field in (_RAW, _ELIGIBLE):
            assert a.pop(field)['linear_quantiles']['max'] == .5
            assert b.pop(field)['linear_quantiles']['max'] == 2/3
    assert before == after


def test_day_gap_lag_and_units(baseline):
    row = population._measure(baseline.minutes, baseline.segments)['unresolved']['segments'][3]
    assert row['original_source_clock_day_counts'] == {'2026-01-02': 3}
    assert row['occupied_bucket_gap_minutes'] == {'30': 1}
    assert row['longest_occupied_run_minutes'] == 1
    assert [(r['lag_minutes'], r['available_encoded_clock_pairs'], r['both_occupied_pairs'])
            for r in row['descriptive_lags']] == [(k, max(40-k, 0), int(k == 30)) for k in (1, 2, 5, 10, 15, 30, 60)]
    for field in (_RAW, _ELIGIBLE):
        assert row[field]['buckets'] == 40
        assert row[field]['zero_denominator_minutes'] == 0
        assert row[field]['linear_quantiles']['p95'] == (39*.95 - 37) * .25


def test_tainted_occupied_minutes_have_distinct_denominators():
    m, segments, expected = _artificial_population(tainted=True)
    measured = population._measure(m, segments)
    population._compare(measured, expected)
    row = measured['unresolved']['segments'][-1]
    assert row[_RAW]['buckets'] == 40 and row[_RAW]['zero_denominator_minutes'] == 0
    assert row[_ELIGIBLE]['buckets'] == 39 and row[_ELIGIBLE]['zero_denominator_minutes'] == 1
    assert row[_ELIGIBLE]['linear_quantiles']['max'] == 1.0
    assert row[_RAW]['linear_quantiles']['p95'] > 0
    assert row[_ELIGIBLE]['linear_quantiles']['p95'] == 0


@pytest.mark.parametrize('rejected', [False, True])
def test_no_denominators_remain_null_even_when_raw_records_exist(rejected):
    t = datetime(2026, 1, 1)
    segment = ReleaseSegment('example', 'test', t, t+timedelta(minutes=3))
    rows = (dict(id='1', Timestamp='2026-01-01 00:00:00.000000', Protocol='0',
                 **{'Total Fwd Packet': '0.5'}),) if rejected else ()
    m = _sealed(make_result((rows,), (segment,)), (segment,)).minutes
    _, row = population._channels(m, segment, range(3))
    assert row[_RAW]['zero_denominator_minutes'] == 3 - int(rejected)
    assert row[_RAW]['linear_quantiles']['max'] == (1.0 if rejected else None)
    assert row[_ELIGIBLE]['buckets'] == 0 and row[_ELIGIBLE]['zero_denominator_minutes'] == 3
    assert row[_ELIGIBLE]['linear_quantiles'] == dict.fromkeys(('min', 'p25', 'p50', 'p75', 'p90', 'p95', 'max'))


@pytest.mark.parametrize('field', ['occupied_bucket_gap_minutes', 'longest_occupied_run_minutes',
                                    'original_source_clock_day_counts', 'original_source_clock_hour_counts',
                                    'descriptive_lags', _RAW, _ELIGIBLE])
def test_both_sides_missing_a_required_projection_is_not_a_match(baseline, field):
    observed = population._measure(baseline.minutes, baseline.segments)
    observed['unresolved']['segments'][3].pop(field)
    with pytest.raises(ValueError, match=_ERROR):
        population._compare(observed, _reference(observed))


@pytest.mark.parametrize('change', ['day', 'gap', 'run', 'lags', 'pairs'])
def test_same_record_counts_do_not_replace_clock_diagnostics(baseline, change):
    observed = population._measure(baseline.minutes, baseline.segments)
    altered = _reference(observed)
    row = altered['unresolved']['segments'][3]
    if change == 'day':
        row['original_source_clock_day_counts'] = {'2026-01-03': 3}
    elif change == 'gap':
        row['occupied_bucket_gap_minutes'] = {'29': 1}
    elif change == 'run':
        row['longest_occupied_run_minutes'] = True
    elif change == 'lags':
        row['descriptive_lags'].reverse()
    else:
        row['descriptive_lags'][-2]['both_occupied_pairs'] = 1.0
    with pytest.raises(ValueError, match=_ERROR):
        population._compare(observed, altered)


@pytest.mark.parametrize('field', [_RAW, _ELIGIBLE])
@pytest.mark.parametrize('change', ['int', 'bool', 'ulp', 'text', 'reason', 'nan'])
def test_quantiles_and_denominator_types_are_exact(baseline, field, change):
    observed = population._measure(baseline.minutes, baseline.segments)
    altered = _reference(observed)
    fraction = altered['unresolved']['segments'][3][field]
    q = fraction['linear_quantiles']
    if change == 'int':
        q['min'] = 0
    elif change == 'bool':
        fraction['zero_denominator_minutes'] = False
    elif change == 'ulp':
        q['max'] = nextafter(q['max'], inf)
    elif change == 'text':
        q['p90'] = '0.0'
    elif change == 'reason':
        fraction['definition'] = 'unregistered_fraction'
    else:
        q['max'] = float('nan')
    with pytest.raises(ValueError, match=_ERROR):
        population._compare(observed, altered)
