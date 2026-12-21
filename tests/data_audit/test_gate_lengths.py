"""Public scalar summaries and artificial integer boundary cases only."""
from fractions import Fraction
import json
import math

import pytest

from tools.data_audit import gate_benchmark, gate_lengths


@pytest.fixture
def facts():
    return gate_benchmark.read_fields()


def _reject(facts):
    with pytest.raises(ValueError, match='^GATE_LENGTHS_MISMATCH$') as error:
        gate_lengths.bounds(facts)
    assert error.value.__suppress_context__


def test_recompute_from_pinned_summary_without_io(facts, monkeypatch):
    def forbidden(*args):
        pytest.fail('the scalar calculation must not open evidence or recompute a report')

    monkeypatch.setattr(gate_benchmark, 'load_report', forbidden)
    monkeypatch.setattr(gate_benchmark, 'read_fields', forbidden)
    monkeypatch.setattr(gate_benchmark.gate_profile, 'read_evidence', forbidden)
    out = gate_lengths.bounds(facts)
    assert out['max_directional_sum'] == 1_201_194_287 < out['coarse_max'] == 1_799_993_999 < 2**31
    directions = out['directions']
    assert [d['threshold'] for d in directions] == [4614, 2977, 4081, 3648, 4504, 4371, 4214, 3495, 5776, 3866]
    assert [d['directional_sum_max'] for d in directions] == [
        1013968025, 869051793, 842502044, 1007114303, 918559271,
        1190459333, 845977355, 946051064, 1201194287, 1100275197]
    for index, cell in enumerate(directions):
        assert cell['day'] == f'2017-07-0{3 + index//2}'
        assert cell['direction'] == ('Fwd', 'Bwd')[index % 2]
        assert cell['reported_sum_max'] <= cell['directional_sum_max']
        # Multiplying two unrelated maxima cannot establish the int32 bound.
        assert cell['packet_max_product'] >= 2**31
    assert max(d['packet_max_product'] for d in directions) == 5_319_073_620
    assert 'sha256' not in json.dumps(out, allow_nan=False)


def test_four_nonnegative_subset_sums_use_each_columns_own_zero_count(facts):
    out = gate_lengths.bounds(facts)
    u = out['aggregate_upper']
    assert u == dict(fwd_packets=435_998_505_561, bwd_packets=571_411_398_957,
                     fwd_length=5_252_853_969_730, bwd_length=1_118_690_940_501_493)
    assert max(u['fwd_packets'] + u['bwd_packets'], u['fwd_length'] + u['bwd_length']) < 2**53
    assert out['exact_binary64_integer_limit'] == 2**53
    assert all(type(value) is int and int(float(value)) == value for value in u.values())
    # The guarantee ends at integer conversion, even consecutive integers
    # can collapse after log1p in the range covered by this bound.
    big = u['bwd_length']
    assert float(big - 1) != float(big)
    assert len({math.log1p(big - k) for k in range(32)}) < 32


@pytest.mark.parametrize('reported, expected', [
    (math.nextafter(3865., 0.), 3865), (3865., 3866), (math.nextafter(3865., math.inf), 3866),
])
def test_integer_threshold_is_strict_even_at_an_integral_average(facts, reported, expected):
    facts['daily'][-1]['fields']['Bwd Segment Size Avg']['max'] = reported
    item = gate_lengths.bounds(facts)['directions'][-1]
    assert item['threshold'] == expected
    assert item['directional_sum_max'] == 284603 * expected - 1


def test_threshold_implication_and_wrong_divisor_counterexample():
    # Bound S < N*K is sharp for an integer nonnegative sum and n<=N.
    for n in range(1, 8):
        for k in range(1, 15):
            assert Fraction(n*k-1, n) < k <= Fraction(n*k, n)
            assert all(Fraction(n*k, actual) >= k for actual in range(1, n+1))
    # A replaced packet list can make a too-large sum appear innocuous.
    assert Fraction(2**31, 400000) < 6000 < Fraction(2**31, 207963)


def test_max_sum_at_product_bound_without_any_rounding_of_the_mean(facts):
    fields = facts['daily'][-1]['fields']
    fields['Bwd Packet Length Max']['max'] = 3865.
    fields['Total Length of Bwd Packet']['max'] = 284603 * 3865
    item = gate_lengths.bounds(facts)['directions'][-1]
    assert item['reported_sum_max'] == item['packet_max_product']
    # An integral segment average plus one yields a looser upper bound
    # than the per-packet maximum in this invented example.
    fields['Total Length of Bwd Packet']['max'] += 1
    _reject(facts)


@pytest.mark.parametrize('mutation', ['file_total', 'table_total', 'both_empty'])
def test_bad_population_cannot_tighten_subset_bounds(facts, mutation):
    first = facts['daily'][0]
    if mutation == 'file_total':
        first['records'] -= 1
        for cell in first['fields'].values():
            cell['finite'] -= 1
    elif mutation == 'table_total':
        facts['complete_groups'] -= 1
    else:
        for field in ('Total Fwd Packet', 'Total Bwd packets', 'Total Length of Fwd Packet',
                      'Total Length of Bwd Packet', 'Fwd Segment Size Avg', 'Bwd Segment Size Avg',
                      'Fwd Packet Length Mean', 'Bwd Packet Length Mean',
                      'Fwd Packet Length Max', 'Bwd Packet Length Max'):
            first['fields'][field]['zero'] = first['records'] - 1
    _reject(facts)


@pytest.mark.parametrize('field, key, value', [
    ('Total Fwd Packet', 'max', 300000), ('Total Fwd Packet', 'max', 219759.0),
    ('Total Fwd Packet', 'max', True), ('Total Bwd packets', 'zero', 18163),
    ('Total Bwd packets', 'min', False), ('Total Length of Bwd Packet', 'max', 869051794),
    ('Total Length of Bwd Packet', 'max', -1), ('Total Length of Fwd Packet', 'zero', 12605),
    ('Fwd Segment Size Avg', 'max', 6000.), ('Fwd Segment Size Avg', 'max', math.nan),
    ('Bwd Segment Size Avg', 'max', math.inf), ('Fwd Segment Size Avg', 'missing', 1),
    ('Fwd Segment Size Avg', 'finite', 371624.), ('Fwd Segment Size Avg', 'negative', False),
    ('Fwd Packet Length Max', 'max', 35.5), ('Fwd Packet Length Max', 'max', 32.),
    ('Bwd Packet Length Max', 'min', -1.), ('Fwd Packet Length Mean', 'zero', 0),
])
def test_untrusted_or_incompatible_extrema(facts, field, key, value):
    facts['daily'][0]['fields'][field][key] = value
    _reject(facts)


@pytest.mark.parametrize('failure', ['script', 'extra', 'missing', 'order', 'duplicate', 'size', 'zero',
                                      'null', 'timestamp', 'filename', 'exception'])
def test_wrong_scope_or_file(facts, failure):
    days = facts['daily']
    if failure == 'script':
        facts['script_matches_report'] = True
    elif failure == 'extra':
        days[0]['fields']['Other'] = {}
    elif failure == 'missing':
        days[0]['fields'].pop('Bwd Segment Size Avg')
    elif failure == 'order':
        days.reverse()
    elif failure == 'duplicate':
        days[1] = days[0]
    elif failure == 'size':
        days.pop()
    elif failure == 'zero':
        days[0]['records'] = False
    elif failure == 'null':
        facts = None
    elif failure == 'timestamp':
        days[0]['timestamp_min'] = days[1]['timestamp_min']
    elif failure == 'filename':
        days[0]['file'] = days[1]['file']
    else:
        days[0]['exceptions']['Fwd Segment Size Avg'] = [0, 0, 0, 0, 1]
    _reject(facts)
