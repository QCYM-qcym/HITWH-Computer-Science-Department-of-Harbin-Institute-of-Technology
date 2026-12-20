"""Check the published aggregate projection and invented header-length effects."""
from copy import deepcopy
from datetime import datetime, timedelta

import numpy as np
import pytest

from tests.core.release_minute_package_cases import make_result
from tools.data_audit import gate_benchmark
from tools.data_audit.gate_benchmark_fields import compare_fields
from traffic_anomaly._release_minutes import ReleaseSegment

_ERROR = '^GATE_BENCHMARK_FIELDS_MISMATCH$'


@pytest.fixture(scope='module')
def facts():
    return gate_benchmark.read_fields()


def test_daily_header_union_is_a_bound_not_an_exact_affected_row_count(facts):
    original = deepcopy(facts)
    result = compare_fields(facts)
    assert facts == original
    assert result == dict(header_columns=91, numeric_columns=86, field_days=430, exception_columns=5,
                          detailed_field_days=90, nonfinite_cells=10, affected_rows=5,
                          header_negatives=[309, 472], header_rows_bounds=[472, 781],
                          daily_header_negatives=[[46, 85], [60, 82], [64, 88], [99, 128], [40, 89]],
                          start_ranges_checked=5, duration_ranges_checked=5)


@pytest.mark.parametrize('change', ['header', 'numeric_columns', 'exception_columns', 'file', 'order', 'short',
                                    'missing', 'extra', 'zero', 'nan', 'drift', 'signed', 'rows', 'bool',
                                    'category', 'outside', 'swap', 'daily', 'hidden'])
def test_exact_scope_and_sparse_exception_vectors(facts, change):
    altered = deepcopy(facts)
    day = altered['daily'][0]
    issues = day['exceptions']
    if change in ('header', 'numeric_columns', 'exception_columns'):
        altered[change].reverse()
    elif change == 'file':
        day['file'] = 'tuesday.csv'
    elif change == 'order':
        altered['daily'].reverse()
    elif change == 'short':
        altered['daily'].pop()
    elif change == 'missing':
        issues.pop('Flow Bytes/s')
    elif change == 'extra':
        issues['unregistered'] = [0] * 5
    elif change == 'zero':
        issues['Protocol'] = [0] * 5
    elif change == 'nan':
        issues['Flow Bytes/s'] = [0, 0, 3, 0, 0]
    elif change == 'drift':
        issues['Flow Bytes/s'][3] = 4
    elif change == 'signed':
        issues['Flow Bytes/s'] = [0, 0, 0, 0, 3]
    elif change == 'rows':
        day['numeric_problem_rows'] = 6
    elif change == 'bool':
        issues['Flow Bytes/s'][0] = False
    elif change == 'category':
        issues['Flow Bytes/s'].append(0)
    elif change == 'outside':
        day['timestamp_min'] = '2017-07-03 11:55:58.598309'
    elif change == 'swap':
        day['timestamp_min'], day['timestamp_max'] = day['timestamp_max'], day['timestamp_min']
    elif change == 'daily':
        day['records'] -= 1
    else:
        day['fields']['Fwd Header Length']['negative'] -= 1
        altered['daily'][1]['fields']['Fwd Header Length']['negative'] += 1
    with pytest.raises(ValueError, match=_ERROR):
        compare_fields(altered)


@pytest.mark.parametrize('name,key,new', [
    ('Protocol', 'zero', 304), ('Protocol', 'min', False), ('Flow Duration', 'max', 119999988),
    ('Flow Duration', 'zero', 2), ('Flow Duration', 'min', 0.0), ('Total Fwd Packet', 'min', -1),
    ('Total Length of Bwd Packet', 'negative', 1), ('Bwd Header Length', 'negative', 0),
    ('Fwd Header Length', 'min', -32769), ('ICMP Type', 'negative', 371530),
    ('Fwd Packet Length Max', 'max', float('nan')), ('Bwd Segment Size Avg', 'max', float('inf')),
    ('Flow Packets/s', 'positive_infinity', 4), ('Flow Bytes/s', 'finite', 371624),
    ('Fwd Packet Length Mean', 'zero', 12605), ('Fwd Segment Size Avg', 'new_key', 0)])
def test_detailed_field_day_drift(facts, name, key, new):
    altered = deepcopy(facts)
    altered['daily'][0]['fields'][name][key] = new
    with pytest.raises(ValueError, match=_ERROR):
        compare_fields(altered)


def test_int16_cast_on_invented_integers_is_not_invertible():
    values = np.array([32767, 32768, 32772, 98308, 32828, 98364, 65536], dtype=np.int64)
    narrowed = values.astype(np.int16)
    assert narrowed.tolist() == [32767, -32768, -32764, -32764, -32708, -32708, 0]
    assert not np.array_equal(narrowed.astype(np.int64), values)


def _artificial(field, *values):
    t = datetime(2026, 1, 1)
    segment = ReleaseSegment('art', 'train', t, t + timedelta(minutes=1))
    rows = tuple(dict(id='same', Timestamp='2026-01-01 00:00:00.000000', **{field: str(v)}) for v in values)
    return make_result((rows,), (segment,))


@pytest.mark.parametrize('direction', ['Fwd', 'Bwd'])
def test_header_length_outside_feature_set_but_inside_duplicate_key(direction):
    header = direction + ' Header Length'
    a, b = _artificial(header, -32764), _artificial(header, 0)
    assert a.source_sha256 != b.source_sha256
    assert a.values == b.values and a.source_valid == b.source_valid == (True,)
    assert _artificial('Total Length of ' + direction + ' Packet', -32764).source_valid == (False,)
    distinct, clamped = _artificial(header, -32764, 0), _artificial(header, 0, 0)
    assert distinct.duplicate_groups == 0 and distinct.source_valid == (True,)
    assert clamped.duplicate_groups == 1 and clamped.source_valid == (False,)
