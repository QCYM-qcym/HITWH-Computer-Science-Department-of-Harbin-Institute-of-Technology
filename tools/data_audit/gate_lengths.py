"""Conditional integer limits from the pinned five-file benchmark summary.

Assume nonnegative integer payloads, successful synchronized updates of the
directional packet list and Commons Math statistics, no list substitution,
and preservation of the indicated integer thresholds on retained rows.
The caller binds the full evidence. Neither the producer nor the historical
inspection script is authenticated by these calculations.
"""
from collections import Counter
from datetime import date
from math import floor, isfinite

from traffic_anomaly.release_minute_contract import _same

from . import gate_benchmark, gate_benchmark_fields, gate_days, gate_lineage

_ERROR = 'GATE_LENGTHS_MISMATCH'
_FILES = ('monday.csv', 'tuesday.csv', 'wednesday.csv', 'thursday.csv', 'friday.csv')
_COUNT_LIMIT = 300_000
_AVG_LIMIT = 6_000
_EXACT = 2**53


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _field(fields, name, rows, kind):
    """Only the ten complete, nonnegative directional fields enter here."""
    cell = fields[name]
    zeros, high = cell['zero'], cell['max']
    _require(type(zeros) is int and 0 < zeros < rows
             and type(high) is kind and isfinite(high) and 0 < high < 2**31)
    expected = dict.fromkeys(gate_benchmark_fields._EXCEPTIONS, 0)
    expected.update(negative=0, finite=rows, zero=zeros, min=kind(0), max=high)
    _require(_same(cell, expected))
    return zeros, high


def _direction(day, fields, rows, side, packets, aggregate):
    empty, n = _field(fields, packets, rows, int)
    zero, length = _field(fields, f'Total Length of {side} Packet', rows, int)
    avg_zero, average = _field(fields, side + ' Segment Size Avg', rows, float)
    max_zero, largest = _field(fields, side + ' Packet Length Max', rows, float)
    mean_zero, mean = _field(fields, side + ' Packet Length Mean', rows, float)
    _require(empty <= zero == avg_zero == max_zero == mean_zero
             and largest.is_integer() and max(average, mean) <= largest <= length)
    _require(n < _COUNT_LIMIT and average < _AVG_LIMIT)
    # For a nonempty direction, the segment average uses getSum()/list.size().
    # If the sum reaches N*K, the nonnegative binary64 accumulator also
    # reaches this exactly representable integer and cannot decrease.
    # Dividing by a size <= N would then reach K, contradicting the maximum.
    # Empty lists have zero sum. Packet Length Mean is a different reduction.
    k = floor(average) + 1
    limit = n*k - 1
    product = n * int(largest)
    _require(length <= limit < 2**31 and length <= product)
    # Separate release-side bound on any subset: use each field's own
    # positive-row count. Maxima need not occur together or be attainable.
    aggregate[side.lower() + '_packets'] += (rows - empty)*n
    aggregate[side.lower() + '_length'] += (rows - zero)*length
    return dict(day=day, direction=side, packets_max=n, segment_avg_max=average,
                threshold=k, directional_sum_max=limit, reported_sum_max=length,
                packet_max_product=product)


def _bounds(facts):
    # _bind checks metadata and preserves the disclosed script disagreement.
    _require(gate_benchmark._bind(facts) is False
             and _same(facts['exception_columns'], gate_benchmark_fields._EXCEPTIONS)
             and type(facts['daily']) is list and len(facts['daily']) == len(_FILES))
    directions, aggregate = [], Counter()
    total = 0
    for number, (name, source) in enumerate(zip(_FILES, facts['daily'], strict=True), 3):
        day = date(2017, 7, number)
        start, end = (gate_lineage._source_clock(source[k]) for k in ('timestamp_min', 'timestamp_max'))
        rows, fields = source['records'], source['fields']
        _require(source['file'] == name and start.date() == end.date() == day and start < end
                 and type(rows) is int and 0 < rows < 2**31 and type(fields) is dict
                 and fields.keys() == gate_benchmark_fields._DETAILED
                 and source['exceptions'].keys() <= {'Flow Bytes/s', 'Flow Packets/s'})
        _require(sum(gate_days._n(cell['rows']) for cell in source['label_category']) == rows)
        total += rows
        for side, field in (('Fwd', 'Total Fwd Packet'), ('Bwd', 'Total Bwd packets')):
            directions.append(_direction(day.isoformat(), fields, rows, side, field, aggregate))
        # A retained flow has at least its first packet in one direction.
        _require(fields['Total Fwd Packet']['zero'] + fields['Total Bwd packets']['zero'] <= rows)
    _require(gate_days._n(facts['complete_groups']) + gate_days._n(facts['complete_excess']) == total)

    # This exactness is for integer conversion only, not log1p, history
    # features or binary32. The coarse check uses two common thresholds.
    _require(all(aggregate['fwd_' + key] + aggregate['bwd_' + key] <= _EXACT
                 for key in ('packets', 'length')))
    return dict(max_directional_sum=max(row['directional_sum_max'] for row in directions),
                coarse_max=(_COUNT_LIMIT-1)*_AVG_LIMIT-1, directions=directions,
                aggregate_upper=dict(aggregate), exact_binary64_integer_limit=_EXACT)


def bounds(facts: dict) -> dict:
    """Check directional and cross-row bounds. No file access or refitting."""
    try:
        return _bounds(facts)
    except (ArithmeticError, ValueError, TypeError, AttributeError, LookupError, RuntimeError):
        raise ValueError(_ERROR) from None
