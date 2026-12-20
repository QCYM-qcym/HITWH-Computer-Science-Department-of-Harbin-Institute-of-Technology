"""Optional verification of three pinned public texts, with no paths or network.

Call verify(script, report, note) on unmodified Git blob bytes. No upstream
code is executed. Raw documents can contain private paths and row examples.
"""
from hashlib import sha256
import json

from traffic_anomaly.release_minute_contract import _same

from . import gate_benchmark

_ERROR = 'GATE_BENCHMARK_TEXT_MISMATCH'


def _require(value):
    if not value:
        raise ValueError(_ERROR)


def _day(source, day, columns, exceptions):
    numeric = source['numeric']
    _require(numeric.keys() == set(columns))
    sparse = {name: [cells[k] for k in exceptions] for name, cells in numeric.items()
              if any(cells[k] for k in exceptions)}
    detailed = {name: {key: n for key, n in numeric[name].items() if key != 'examples'}
                for name in day['fields']}
    # Some whole extrema in the excerpt omit the .0 in the source. Do
    # not coerce count fields, fractional values or other JSON types.
    for name, values in detailed.items():
        for key in ('min', 'max'):
            number = values[key]
            if type(day['fields'][name][key]) is int and type(number) is float:
                _require(number.is_integer() and abs(number) < 2**53)
                values[key] = int(number)
    labels = {k: source[k] for k in ('file', 'records', 'numeric_problem_rows',
                                     'timestamp_min', 'timestamp_max', 'label_category')}
    _require(_same(day, dict(**labels, fields=detailed, exceptions=sparse)))


def _compare(source, facts):
    _require(source['script_sha256'] == facts['reported_script_sha256']
             and source['generated_at_utc'] == facts['generated_at_utc']
             and _same(source['archive_entries'], facts['archive_entries'])
             and _same(source['columns'], facts['header']))
    before = source['integrity_before']
    _require(_same(before, source['integrity_after']) and facts['integrity_equal'] is True)
    integrity = [dict(name=name, bytes=item['bytes'], sha256=item['sha256'], crc32=item['crc32'])
                 for name, item in before.items()]
    _require(_same(integrity, facts['integrity']))
    complete = source['duplicates']['complete_records']
    _require(_same([complete['unique_groups'], complete['excess_rows']],
                   [facts['complete_groups'], facts['complete_excess']]))
    for raw, day in zip(source['files'], facts['daily'], strict=True):
        _day(raw, day, facts['numeric_columns'], facts['exception_columns'])


def verify(script, report, note):
    """Reject every other snapshot before parsing JSON. Return no source text."""
    try:
        for data, (_, length, _, digest) in zip((script, report, note), gate_benchmark._SOURCES, strict=True):
            _require(type(data) is bytes and len(data) == length and sha256(data).hexdigest() == digest)
        facts = gate_benchmark.read_fields()
        _require(gate_benchmark._bind(facts) is False)
        _require(facts['reported_script_sha256'].encode('ascii') in note)
        _compare(json.loads(report), facts)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OSError, RecursionError):
        raise ValueError(_ERROR) from None
