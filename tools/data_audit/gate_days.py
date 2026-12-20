"""Reconcile the five published file marginals with seven completion ranges.

This snapshot has one source file per encoded day and no unplaced records.
Cross-partition completions remain in the registered raw counts. Marginals
cannot prove a row-level match, a source time zone or acquisition coverage.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime

from .c17_g13u import CHANNELS, POLICIES, _channel

_ERROR = 'GATE_DAY_MISMATCH'
_RAW = (*CHANNELS, 'excluded_protocol')


def _require(condition):
    if not condition:
        raise ValueError(_ERROR)


def _n(value):
    _require(type(value) is int and value >= 0)
    return value


def _counts(values, total, keys=None):
    _require(type(values) is dict and all(type(k) is str for k in values)
             and sum(_n(v) for v in values.values()) == total)
    if keys is None:
        _require(all(values.values()))
    else:
        _require(values.keys() == set(keys))
    return Counter(values)


def _marginals(row, count, attempted):
    labels = _counts(row['source_labels'], count)
    categories = _counts(row['source_attempted_categories'], count)
    _require(sum(labels[k] for k in attempted) == count - categories['-1'])
    return labels, categories


def _channels(row, registered, eligible):
    raw = _counts(row['raw_protocol_channels'], registered, _RAW)
    kept = _counts(row['eligible_protocol_channels'], eligible, CHANNELS)
    _require(raw['excluded_protocol'] == 0 and kept <= raw)
    return raw, kept


def _segment(spec, time, channel, policies, attempted):
    raw = _n(time['released_rows_completing_in_range'])
    cross = _n(time['boundary_crossing_rows_ending_in_range'])
    kept = raw - cross
    _require(time['id'] == channel['id'] == spec['id'] and channel['role'] == spec['role']
             and _n(channel['raw_completed_records']) == raw and _n(channel['excluded_records']) == cross
             and _n(channel['eligible_completed_records']) == kept
             and all(channel[k] is True for k in ('record_conservation', 'raw_channel_conservation',
                                                    'eligible_channel_conservation')))
    channels, eligible = _channels(channel, raw, kept)
    marginals = []
    for row in policies:
        _require(row['id'] == spec['id'] and row['role'] == spec['role']
                 and _n(row['raw_completed_records']) == raw and _n(row['eligible_completed_records']) == kept
                 and _counts(row['flow_reasons'], cross) == Counter(cross_partition=cross))
        marginals.append(_marginals(row, raw, attempted))
    _require(all(pair == marginals[0] for pair in marginals))
    return (*marginals[0], channels, eligible)


def _difference(whole, parts):
    # Counter subtraction with '-' would silently discard a negative count.
    remaining = whole.copy()
    for part in parts:
        remaining.subtract(part)
    _require(all(n >= 0 for n in remaining.values()))
    return remaining


def _day(day, row, parts, outside, attempted):
    n = _n(row['rows'])
    registered = _n(row['in_candidate_ranges'])
    eligible = _n(row['eligible_completed_records'])
    cross = registered - eligible
    _require(n == registered + outside and _n(row['excluded_records']) == n - eligible
             and _counts(row['flow_reasons'], n - eligible) == Counter(
                 outside_candidate_ranges=outside, cross_partition=cross))
    labels, cats = _marginals(row, n, attempted)
    raw, kept = _channels(row, n, eligible)
    observed = Counter()
    for protocol, count in _counts(row['protocol_counts'], n).items():
        observed[_channel(protocol)] += count
    _require(observed == raw)
    by_label, by_cat, by_channel, by_kept = zip(*parts, strict=True)
    other_labels = _difference(labels, by_label)
    other_categories = _difference(cats, by_cat)
    other_channels = _difference(raw, by_channel)
    _require(other_labels == Counter(BENIGN=outside) and other_categories == Counter({'-1': outside})
             and other_channels.total() == outside and not _difference(kept, by_kept).total())
    unresolved = row['unresolved']
    unclassified = raw['unresolved'] - kept['unresolved']
    _require(_n(unresolved['record_count']) == raw['unresolved']
             and _n(unresolved['eligible_record_count']) == kept['unresolved']
             and _n(unresolved['unplaced_records']) == 0
             and _counts(unresolved['excluded_reasons'], unclassified) == Counter(
                 outside_candidate_ranges=other_channels['unresolved'],
                 cross_partition=unclassified - other_channels['unresolved']))
    return dict(day=day, rows=n, registered=registered, outside=outside, cross_partition=cross,
                eligible=eligible, outside_channels={k: other_channels[k] for k in CHANNELS},
                outside_benign=other_labels['BENIGN'], attempted=n - cats['-1'])


def _check(old, config, result):
    times = old['time_only_label_blind_profile']
    prior = old['release_record_profile']
    specs = config['candidate_registration']['segments']
    attempted = config['labels']['attempted']
    _require(len(specs) == 7 and _n(result['unplaced_invalid_rows']) == 0
             and _n(result['unresolved_source_protocol']) == _n(config['unresolved_source_protocol']) == 0
             and set(result['policies']) == set(POLICIES))
    groups = {}
    rows = [result['policies'][p]['segments'] for p in POLICIES]
    for spec, clock, channels, *policies in zip(specs, times['time_only_candidate_supply'],
            result['record_channels']['segments'], *rows, strict=True):
        start, end = (datetime.fromisoformat(spec[k]) for k in ('start', 'end'))
        _require(start < end and start.date() == end.date())
        groups.setdefault(start.date().isoformat(), []).append(_segment(spec, clock, channels, policies, attempted))
    outside = times['outside_candidate_completion_rows']
    names = config['expected_input_order']
    _require(names == old['file_id_order'] and len(names) == len(groups) == 5
             and outside.keys() == set(names) and list(groups) == sorted(groups)
             and [len(group) for group in groups.values()] == [3, 1, 1, 1, 1])
    days = []
    sources = zip(groups, names, times['files'], prior['files'], result['files'], strict=True)
    for i, (day, name, clock, original, row) in enumerate(sources, 1):
        n = _n(row['rows'])
        _require(clock['file'] == name and original['file_id'] == row['file_id'] == f'input_{i}'
                 and _n(clock['rows']) == _n(original['rows']) == n)
        for key in ('labels', 'attempted_categories'):
            _require(dict(_counts(original[key], n)) == row['source_' + key])
        for key in ('start_dates', 'end_dates_under_us'):
            _counts(clock[key], n, [day])
        for key in ('min_start', 'max_start', 'min_end_under_us', 'max_end_under_us'):
            _require(datetime.fromisoformat(clock[key]).date().isoformat() == day)
        days.append(_day(day, row, groups[day], _n(outside[name]), attempted))

    total = sum(d['rows'] for d in days)
    eligible = sum(d['eligible'] for d in days)
    overall = result['all_source']
    _require(total == _n(result['input_rows']) == _n(overall['raw_records']) == _n(times['total_rows'])
             == _n(prior['input_rows']) and overall['raw_channel_conservation'] is True
             and overall['eligible_channel_conservation'] is True
             and eligible == _n(overall['eligible_completed_records'])
             and total - eligible == _n(overall['excluded_records'])
             and _counts(result['flow_reasons'], total - eligible) == Counter(
                 outside_candidate_ranges=sum(d['outside'] for d in days),
                 cross_partition=sum(d['cross_partition'] for d in days)))
    for key in ('labels', 'attempted_categories'):
        _require(dict(_counts(prior[key], total)) == result['source_' + key])
    for owner, key in ((result, 'source_labels'), (result, 'source_attempted_categories'),
                       (result, 'protocol_counts'), (overall, 'raw_protocol_channels'),
                       (overall, 'eligible_protocol_channels')):
        expected = Counter()
        for row in result['files']:
            expected.update(row[key])
        _counts(owner[key], expected.total(), expected)
        _require(owner[key] == dict(expected))
    return days


def summarize(old, config, result):
    """Return daily aggregate checks from the already pinned I1 and G13U documents."""
    try:
        return _check(old, config, result)
    except (KeyError, TypeError, ValueError, IndexError, AttributeError, ArithmeticError):
        raise ValueError(_ERROR) from None
