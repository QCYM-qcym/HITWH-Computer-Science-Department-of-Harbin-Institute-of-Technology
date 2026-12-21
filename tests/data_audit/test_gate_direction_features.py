"""Synthetic 91-column rows show which zero fields affect feature 13."""
from datetime import datetime, timedelta

from tests.core.release_minute_package_cases import make_result
from tools.data_audit.c17_g13u import aggregate_candidate_records
from traffic_anomaly._release_minutes import ReleaseSegment


def test_zero_lengths_and_headers_do_not_replace_backward_packet_count():
    start = datetime(2026, 1, 1)
    segment = ReleaseSegment('art', 'test', start, start + timedelta(minutes=1))
    rows, records = [], []
    # Invented records. Even with a zero reverse header and source length,
    # a record may have a reverse packet. Only the last row lacks one.
    for i, (protocol, packets, header) in enumerate(((0, 1, 0), (6, 1, 20), (0, 0, 0))):
        rows.append({'id': str(i), 'Timestamp': '2026-01-01 00:00:00.000000',
                     'Protocol': str(protocol), 'Total Fwd Packet': '1', 'Total Bwd packets': str(packets),
                     'Total Length of Fwd Packet': '0', 'Total Length of Bwd Packet': '0',
                     'Bwd Header Length': str(header)})
        records.append(dict(duration_us=0, protocol=protocol, fwd_packets=1, bwd_packets=packets,
                            fwd_length=0, bwd_length=0))
    result = make_result((tuple(rows),), (segment,))
    assert result.source_valid == (True,)
    expected = (3, 3, 2, 0, 0, 1, 0, 0, 2, 0, 0, 0, 1)
    assert result.values == (expected,)
    assert tuple(aggregate_candidate_records(records)['features'].values()) == expected
