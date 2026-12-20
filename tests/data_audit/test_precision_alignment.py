"""Exact feature and Q90 agreement on invented integer counts and microseconds."""
from decimal import Inexact, localcontext
from fractions import Fraction

import pytest

from tools.data_audit import c17_g13u
from traffic_anomaly import _release_minutes as release
from traffic_anomaly._release_csv import EXPECTED_HEADER, _parse_row
from traffic_anomaly.release_if_breakdown import _count_q90


@pytest.mark.parametrize('durations,median,p95', [
    ([1, 3], 2, Fraction(29, 10)),
    ([0, 1], Fraction(1, 2), Fraction(19, 20)),
    ([9, 3, 1, 5], 4, Fraction(42, 5)),
    ([0], 0, 0),
])
def test_all_thirteen_features_match_exact_microsecond_interpolation(durations, median, p95):
    rows, records = [], []
    for i, duration in enumerate(durations, 1):
        protocol = (6, 17, 1, 0)[i - 1]
        values = {
            'Timestamp': '2026-01-01 00:00:00.000000', 'Label': 'BENIGN',
            'Flow Duration': str(duration), 'Protocol': str(protocol),
            'Total Fwd Packet': str(i), 'Total Bwd packets': str(i - 1),
            'Total Length of Fwd Packet': str(10 * i), 'Total Length of Bwd Packet': str(5 * (i - 1)),
        }
        rows.append(_parse_row(tuple(values.get(k, '0') for k in EXPECTED_HEADER), 0, i, 20))
        records.append(dict(duration_us=duration, protocol=protocol, fwd_packets=i,
                            bwd_packets=i - 1, fwd_length=10 * i, bwd_length=5 * (i - 1)))
    assert all(not row.reasons for row in rows)
    expected_seconds = tuple(float(Fraction(us) / 1_000_000) for us in (max(durations), median, p95))
    reference = release._features(rows)
    assert reference[9:12] == expected_seconds
    result = c17_g13u.aggregate_candidate_records(records)
    assert tuple(result['features']) == release.G13U_FEATURE_NAMES
    assert tuple(result['features'].values()) == reference


@pytest.mark.parametrize('trap', [False, True])
@pytest.mark.parametrize('counts,expected,high', [
    ([1] * 9 + [11], 2.0, (3, 42, 43)),
    ([1] * 9 + [10], 1.9, (2, 3, 42, 43)),
    ([3, 3, 3], 3.0, (42, 43)),
    ([42], 42.0, (43,)),
])
def test_q90_decision_survives_low_decimal_precision(counts, expected, high, trap):
    with localcontext() as context:
        context.prec = 1
        context.traps[Inexact] = trap
        assert _count_q90(counts) == expected
        actual = c17_g13u._quantile(counts, .9)
        assert tuple(n for n in (1, 2, 3, 42, 43) if n > actual) == high
        assert actual == expected
