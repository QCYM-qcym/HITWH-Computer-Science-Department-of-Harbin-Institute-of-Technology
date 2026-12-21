"""Distinguish zero backward packets (feature 13) from zero bytes.

The caller binds the external field table and G13U aggregates. Marginal
differences do not locate rows. Conditional minima additionally assume
the reference directional/header rules and the timing report's conditions.
"""
from datetime import datetime

from . import gate_benchmark_fields, gate_report, gate_timing, gate_zero
from .gate_days import _n

_ERROR = 'GATE_BACKWARD_MISMATCH'
_COMMON = ('common_code0_rows_min', 'common_code0_minutes_min',
           'common_code0_trigger_rows_min', 'common_code0_trigger_minutes_min',
           'common_code0_crossing_minutes_min')


def _require(value):
    if not value:
        raise ValueError(_ERROR)


def _check(report, expected):
    body = report.copy()
    _require(body.pop('report_sha256') == expected)
    gate_report.checked(lambda: body, expected, _ERROR)


def _margins(day, source, clock):
    n = _n(day['records'])
    fields = day['fields']

    def zeros(name):
        cells = fields[name]
        count = _n(cells['zero'])
        _require(count + _n(cells['negative']) <= _n(cells['finite']) == n)
        _require(name in gate_benchmark_fields._HEADERS or cells['negative'] == 0)
        return count

    stamp = datetime.fromisoformat(clock['day'])
    _require(day['file'] == ('monday', 'tuesday', 'wednesday', 'thursday', 'friday')[stamp.weekday()]+'.csv'
             and all(datetime.fromisoformat(day[k]).date() == stamp.date()
                     for k in ('timestamp_min', 'timestamp_max'))
             and n == _n(source['rows']) == sum(_n(v) for v in source['protocol_counts'].values())
             and n == _n(source['excluded_records']) + _n(source['eligible_completed_records']))
    for code, channel in (('0', 'unresolved'), ('1', 'known_other'), ('6', 'tcp'), ('17', 'udp')):
        _require(source['protocol_counts'][code] == _n(source['raw_protocol_channels'][channel]))
    code0 = _n(source['protocol_counts']['0'])
    _require(code0 == zeros('Protocol') == clock['rows'])
    both = code0 + _n(source['protocol_counts']['1'])
    f, b = zeros('Total Fwd Packet'), zeros('Total Bwd packets')
    for side, empty in (('Fwd', f), ('Bwd', b)):
        length = zeros('Total Length of '+side+' Packet')
        _require(empty <= length and all(zeros(side+' '+stat) == length
                                         for stat in gate_benchmark_fields._STATS))
    # In the reference path a non-TCP flow starts in the forward direction.
    # Zero forward counts and protocol 0/1 are disjoint. The observed forward
    # header margin is exhausted by these two sets. This does not extend to
    # backward counts: both sets can overlap there.
    _require(f <= _n(source['protocol_counts']['6']) and f+b <= n
             and zeros('Fwd Header Length') == f + both)
    header = zeros('Bwd Header Length')
    _require(header >= max(b, both))
    return dict(day=clock['day'], empty_fwd=f, empty_bwd=b,
                zero_bwd_length=zeros('Total Length of Bwd Packet'),
                excess=header-b, code01_empty_bwd_min=max(0, both-(header-b)))


def _common(day, clock, common, crossing):
    # Each positive backward count on code 0 spends one excess zero header.
    # Other protocols can spend this budget too. To give a lower bound,
    # charge the entire day's budget against each target independently.
    excess = day['excess']
    rows = common['common'][0]
    minutes = crossing['h30']['occupied']
    _require(common['id'] == crossing['id'] and minutes <= rows <= clock['rows'])
    tail = clock['tail_max']
    return dict(common_code0_rows_min=max(0, rows-excess),
                common_code0_minutes_min=max(0, minutes-excess),
                common_code0_trigger_rows_min=max(0, rows-excess-tail),
                common_code0_trigger_minutes_min=max(0, minutes-excess-tail),
                common_code0_crossing_minutes_min=max(0, crossing['h30']['crossing_min']-excess))


def bounds(facts, g, zero, timing):
    """Return packet/length margins and separate conditional code-0 bounds."""
    try:
        _check(zero, gate_zero.REVIEWED_SHA256)
        _check(timing, gate_timing.REVIEWED_SHA256)
        clocks = timing['timeout']['days']
        days = [_margins(day, source, clock)
                for day, source, clock in zip(facts['daily'], g['files'], clocks, strict=True)]
        for day, clock, common, crossing in zip(days[1:], clocks[1:], zero['bounds']['segments'][3:],
                                               timing['crossing']['days'], strict=True):
            day.update(_common(day, clock, common, crossing))
        source = g['all_source']
        excluded = _n(source['excluded_records'])
        _require(_n(g['unresolved_source_protocol']) == 0
                 and _n(source['raw_records']) == sum(f['rows'] for f in g['files'])
                 == excluded + _n(source['eligible_completed_records'])
                 and excluded == sum(_n(f['excluded_records']) for f in g['files']))
        margins = {k: sum(day[k] for day in days) for k in ('empty_fwd', 'empty_bwd', 'zero_bwd_length')}
        # Set difference alone suffices. Exclusions are records, not whole
        # invalid buckets. No implication that these rows become inputs.
        lower = max(0, margins['zero_bwd_length'] - margins['empty_bwd'])
        return dict(**margins, has_bwd_zero_length_min=lower,
                    eligible_has_bwd_zero_length_min=max(0, lower-excluded),
                    conditional_on_reference=['EMPTY_DIRECTION_ZERO_HEADER_AND_LENGTH',
                        'NON_TCP_FIRST_PACKET_FORWARD', 'CODE_0_AND_1_ZERO_HEADER',
                        'SAME_RELEASED_ROWS_AND_FIELDS', 'INHERIT_TIMING_ASSUMPTIONS'],
                    daily_excess=[d['excess'] for d in days],
                    code01_empty_bwd_min=sum(day['code01_empty_bwd_min'] for day in days),
                    days=days, **{k: sum(day[k] for day in days[1:]) for k in _COMMON})
    except (TypeError, ValueError, ArithmeticError, AttributeError, KeyError, IndexError):
        raise ValueError(_ERROR) from None
