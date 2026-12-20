"""Cross-check external day × label × category frequencies against I1/G13U.

Only the two project audits and the later external summary provide daily
joint counts here. The authors' tables report separate margins. Prohori
reports pooled classes after grouping attempts with benign records.
"""
from collections import Counter

from traffic_anomaly.release_minute_contract import _same

from . import gate_profile, gate_witness, gate_witness_counts

_ERROR = 'GATE_BENCHMARK_COUNTS_MISMATCH'


def _require(condition):
    if not condition:
        raise ValueError(_ERROR)


def _joint(items, expected):
    # Adapt the single different key. Reject duplicate category entries
    # before constructing a Counter, even if they would sum correctly.
    _require(type(items) is list and 0 < len(items) == len(expected))
    converted = []
    for cell in items:
        _require(type(cell) is dict and cell.keys() == {'label', 'category', 'rows'}
                 and type(cell['label']) is str and type(cell['category']) is str)
        converted.append(dict(label=cell['label'], attempted_category=cell['category'], rows=cell['rows']))
    counts = gate_profile._pairs(converted)
    _require(counts == expected)
    return counts


def _compare(facts):
    profile, evidence = gate_profile.report_and_evidence()
    old, _, audit, author = evidence
    prior, current = old['minute_audit'], audit['actual_result']
    external = gate_witness.read_fields()
    # Reuse the earlier binding of the two audit versions, source vocabulary,
    # author margins and pooled summary to this same reviewed profile.
    reference = gate_witness_counts.compare(external, profile, evidence)

    entries = facts['daily']
    _require(type(entries) is list and len(entries) == len(profile['resources']))
    sizes, pooled, grouped = [], Counter(), Counter()
    label_entries = category_entries = attempted = 0
    for day, resource, first, second, note, summary in zip(
            entries, profile['resources'], prior['files'], current['files'],
            author['files'], reference['daily'], strict=True):
        _require(day['file'] == resource['name'] == note['day'] + '.csv'
                 and _same(day['records'], resource['rows']))
        cells = _joint(day['label_category'], gate_profile._pairs(first['label_category_counts']))
        _require(cells == gate_profile._pairs(second['label_category_counts'])
                 and cells.total() == day['records'])
        labels, categories = Counter(), Counter()
        for (label, category), n in cells.items():
            labels[label] += n
            categories[category] += n
            # All nonempty categories are valid attempts in this snapshot.
            # This arithmetic comparison never changes a project label.
            key = 'BENIGN_WITH_ATTEMPTED' if label == 'BENIGN' or category != '-1' else label
            grouped[key] += n
        _require(_same(dict(labels), note['labels']) and _same(dict(categories), note['attempted_categories'])
                 and day['records'] - categories['-1'] == summary['attempted'])
        sizes.append(len(cells))
        label_entries += len(labels)
        category_entries += len(categories)
        attempted += day['records'] - categories['-1']
        pooled.update(cells)

    author_counts = profile['source_evidence']
    _require(pooled == gate_profile._pairs(prior['label_category_counts'])
             == gate_profile._pairs(current['label_category_counts'])
             and len(pooled) == profile['observed_label_category_pairs']
             and pooled.total() == reference['rows'] and attempted == reference['attempted']
             and label_entries == author_counts['label_day_entries']
             and category_entries == author_counts['attempted_category_day_entries']
             and _same(dict(grouped), external['classes']) and len(grouped) == reference['matched_groups'])
    return dict(daily_pairs=sizes, matched_daily_pairs=sum(sizes), unique_pairs=len(pooled),
                observed_labels=len({label for label, _ in pooled}),
                observed_categories=len({code for _, code in pooled}),
                label_day_entries=label_entries, category_day_entries=category_entries,
                matched_groups=len(grouped), rows=pooled.total(), attempted=attempted)


def compare_counts(facts: dict) -> dict:
    """Compare pinned aggregate cells only. The parent report binds the source."""
    try:
        return _compare(facts)
    except (ValueError, LookupError, AttributeError, TypeError, ArithmeticError):
        raise ValueError(_ERROR) from None
