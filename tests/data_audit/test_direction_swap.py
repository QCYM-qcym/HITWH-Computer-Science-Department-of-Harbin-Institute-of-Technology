"""Synthetic paired-column sensitivity only, not a correction of published records."""
from datetime import datetime

import pytest

from tests.core.release_minute_package_cases import make_result, plain_members
from traffic_anomaly._release_minutes import ReleaseSegment
from traffic_anomaly.candidate_inputs import G13U_FEATURE_NAMES
from traffic_anomaly.release_minute_contract import decode_release_minute_package


_SEGMENTS = (ReleaseSegment('synthetic', 'test', datetime(2026, 1, 1), datetime(2026, 1, 1, 0, 1)),)
_PACKETS = ('Total Fwd Packet', 'Total Bwd packets')
_LENGTHS = ('Total Length of Fwd Packet', 'Total Length of Bwd Packet')


def _aggregate(tcp, swap):
    # An asymmetric UDP row makes a swap of the entire minute detectable.
    udp = {'id': '0', 'Timestamp': '2026-01-01 00:00:01.000000', 'Protocol': '17',
           'Flow Duration': '3000000', 'Total Fwd Packet': '4', 'Total Bwd packets': '3',
           'Total Length of Fwd Packet': '40', 'Total Length of Bwd Packet': '30'}
    row = {'id': '1', 'Timestamp': '2026-01-01 00:00:02.000000', 'Protocol': '6',
           'Flow Duration': '1000000', 'Label': 'Botnet - Attempted', 'Attempted Category': '0',
           **dict(zip(_PACKETS + _LENGTHS, map(str, tcp), strict=True))}
    if swap:
        for left, right in (_PACKETS, _LENGTHS):
            row[left], row[right] = row[right], row[left]
    result = make_result(((udp, row),), _SEGMENTS)
    package = decode_release_minute_package(plain_members(result, _SEGMENTS))
    assert package.minutes == result
    return package


@pytest.mark.parametrize('tcp,before,after', [
    # Four directional sums and the count of records without backward packets.
    ((5, 2, 50, 20), (9, 5, 90, 50, 0), (6, 8, 60, 80, 0)),
    ((5, 0, 50, 0), (9, 3, 90, 30, 1), (4, 8, 40, 80, 0)),
    ((0, 5, 0, 50), (4, 8, 40, 80, 0), (9, 3, 90, 30, 1)),
    ((2, 2, 50, 20), (6, 5, 90, 50, 0), (6, 5, 60, 80, 0)),
    ((5, 2, 0, 0), (9, 5, 40, 30, 0), (6, 8, 40, 30, 0)),
    ((2, 2, 20, 20), (6, 5, 60, 50, 0), (6, 5, 60, 50, 0)),
])
def test_direction_swap(tcp, before, after):
    a, b = (_aggregate(tcp, flag) for flag in (False, True))
    assert a.minutes.feature_names == b.minutes.feature_names == G13U_FEATURE_NAMES
    assert a.minutes.source_valid == b.minutes.source_valid == (True,)
    assert a.minutes.timestamps == b.minutes.timestamps
    assert a.minutes.bucket_counts == b.minutes.bucket_counts
    assert a.minutes.label_kinds == b.minutes.label_kinds == (('unknown', 'normal', 'attack'),)
    x, y = a.minutes.values[0], b.minutes.values[0]
    assert x[1:5] + x[12:] == before
    assert y[1:5] + y[12:] == after
    assert sum(x[1:3]) == sum(y[1:3]) == 7 + sum(tcp[:2])
    assert sum(x[3:5]) == sum(y[3:5]) == 70 + sum(tcp[2:])
    assert x[:1] + x[5:12] == y[:1] + y[5:12] == (2, 1, 1, 0, 0, 3, 2, 2.9)
    assert (a.identity == b.identity) is (tcp[0] == tcp[1] and tcp[2] == tcp[3])
