"""Reconcile external field summaries with I1 and G13U without opening CSVs.

Header-length counts and detailed extrema come from the external report.
I1 supplies field health, duration and start-time summaries. Neither report
locates the original negative header cells or overlaps between directions.
"""
from math import isfinite

from traffic_anomaly.release_minute_contract import _same

from . import gate_profile, gate_rate_evidence

_ERROR = 'GATE_BENCHMARK_FIELDS_MISMATCH'
_EXCEPTIONS = ['missing', 'non_numeric', 'nan', 'positive_infinity', 'negative_infinity']
_HEADERS = ('Fwd Header Length', 'Bwd Header Length')
_ICMP = ('ICMP Code', 'ICMP Type')
_STATS = ('Packet Length Max', 'Packet Length Mean', 'Segment Size Avg')
_DETAILED = {'Protocol', 'Flow Duration', 'Total Fwd Packet', 'Total Bwd packets',
             'Total Length of Fwd Packet', 'Total Length of Bwd Packet', *_HEADERS, *_ICMP,
             'Flow Packets/s', 'Flow Bytes/s',
             *(d + ' ' + k for d in ('Fwd', 'Bwd') for k in _STATS)}


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _details(fields, n, exceptions, clock, protocols):
    _require(type(fields) is dict and fields.keys() == _DETAILED)
    for name, cells in fields.items():
        _require(type(cells) is dict and cells.keys() == {*_EXCEPTIONS, 'finite', 'negative', 'zero', 'min', 'max'})
        counts = exceptions.get(name, [0] * len(_EXCEPTIONS))
        _require(_same([cells[k] for k in _EXCEPTIONS], counts) and _same(cells['finite'], n - sum(counts)))
        zero, negative, low, high = (cells[k] for k in ('zero', 'negative', 'min', 'max'))
        _require(type(zero) is type(negative) is int and min(zero, negative) >= 0
                 and zero + negative < cells['finite']
                 and all(type(v) in (int, float) and isfinite(v) for v in (low, high))
                 and low <= high and high > 0 and (low < 0) == bool(negative))
        if name in _HEADERS:
            _require(type(low) is type(high) is int and -32768 <= low < 0 < high <= 32767)
        elif name in _ICMP:
            _require(low == -1 and negative == n - protocols['1'])
        else:
            _require(negative == 0 and (low == 0) == bool(zero))
    for direction in ('Fwd', 'Bwd'):
        # Compare marginal counts only. Equal counts do not identify rows.
        empty = fields[f'Total Length of {direction} Packet']['zero']
        _require(all(fields[direction+' '+k]['zero'] == empty for k in _STATS))
    for name, expected in (
            ('Protocol', [protocols['0'], min(map(int, protocols)), max(map(int, protocols))]),
            ('Flow Duration', [clock['zero_duration'], clock['duration_raw_min'], clock['duration_raw_max']])):
        _require(_same([fields[name][k] for k in ('zero', 'min', 'max')], expected))
    return [fields[k]['negative'] for k in _HEADERS]


def _compare(facts):
    profile, (old, cfg, audit, _) = gate_profile.report_and_evidence()
    gate_profile.require_reviewed(profile)
    result = audit['actual_result']
    marks = gate_rate_evidence.validate(old, cfg, result)
    columns = cfg['numeric_columns']
    _require(type(facts['daily']) is list and len(facts['daily']) == 5
             and _same(facts['header'], old['header']) and len(old['header']) == 91
             and _same(facts['numeric_columns'], columns) and len(columns) == 86
             and _same(facts['exception_columns'], _EXCEPTIONS)
             and set(_HEADERS).isdisjoint(cfg['columns'].values()))
    daily = []
    cells = affected = 0
    for day, source, clock, current in zip(facts['daily'], old['release_record_profile']['files'],
            old['time_only_label_blind_profile']['files'], result['files'], strict=True):
        _require(day['file'] == clock['file'] and _same(day['records'], source['rows'])
                 and day['timestamp_min'] == clock['min_start'] and day['timestamp_max'] == clock['max_start']
                 and _same(day['numeric_problem_rows'], source['source_field_issue_rows']))
        # The prior rate validation proves every nonfinite is positive
        # infinity, and excludes missing/non-numeric cells for this release.
        sparse = {}
        for name in columns:
            stats = source['fields'][name]
            values = [stats['missing'], stats['unparseable_numeric'], 0, stats['nonfinite'], 0]
            if any(values):
                sparse[name] = values
            cells += stats['nonfinite']
        _require(_same(day['exceptions'], sparse))
        affected += day['numeric_problem_rows']
        daily.append(_details(day['fields'], source['rows'], sparse, clock, current['protocol_counts']))

    # The direction counts are pinned external observations, not I1 results.
    _require(daily == [[46, 85], [60, 82], [64, 88], [99, 128], [40, 89]] and affected == len(marks))
    lower = sum(max(pair) for pair in daily)
    upper = sum(min(sum(pair), day['records']) for pair, day in zip(daily, facts['daily'], strict=True))
    return dict(header_columns=len(old['header']), numeric_columns=len(columns), field_days=len(columns)*len(daily),
                exception_columns=len(_EXCEPTIONS), detailed_field_days=len(_DETAILED)*len(daily),
                nonfinite_cells=cells, affected_rows=affected, header_negatives=list(map(sum, zip(*daily, strict=True))),
                header_rows_bounds=[lower, upper], daily_header_negatives=daily,
                start_ranges_checked=len(daily), duration_ranges_checked=len(daily))


def compare_fields(facts: dict) -> dict:
    """Check only the compact aggregate fields. The caller pins the source."""
    try:
        return _compare(facts)
    except (ValueError, LookupError, TypeError, ArithmeticError, AttributeError):
        raise ValueError(_ERROR) from None
