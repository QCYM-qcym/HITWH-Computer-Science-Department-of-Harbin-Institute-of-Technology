"""Shared 176-minute in-memory reference. Does not touch the given directory."""
from datetime import datetime
import hashlib
import json

from traffic_anomaly._release_csv import ReleaseFixtureBudget, _parse_release_csv
from traffic_anomaly._release_minutes import ReleaseSegment, _aggregate_release_minutes
from traffic_anomaly.release_example import build_release_example
from traffic_anomaly.release_minute_contract import (
    decode_release_minute_package, encode_release_minute_package,
)


def artificial_minutes(directory):
    # Rebuild the fixed raw package without invoking the supervisor,
    # its worker, SQLite or any disk codecs.
    sample = dict(build_release_example(source_csv_path=directory / 'artificial.csv').members)
    source = sample['artificial.csv']
    assert len(source) == 47631
    assert hashlib.sha256(source).hexdigest() == 'e11538582584118e8d0e94605d8136ee09de9485e5a9420853f1cd9b57af11da'
    rows = json.loads(sample['recipe.json'])['segments']
    segments = tuple(ReleaseSegment(r['id'], r['role'], datetime.fromisoformat(r['start']),
                                    datetime.fromisoformat(r['end'])) for r in rows)
    batch = _parse_release_csv((source,), budget=ReleaseFixtureBudget(max_rows=176))
    minutes = _aggregate_release_minutes(batch, segments, max_minutes=176)
    raw = dict(encode_release_minute_package(minutes, segments))
    return source, raw, decode_release_minute_package(raw)
