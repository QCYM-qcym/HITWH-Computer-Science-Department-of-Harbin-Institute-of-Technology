"""Compare third-party pre-cleaning row totals with the pinned daily counts.

The external publication reports groups over the five files combined. Daily
diagnostics below are internal cross-checks against the authors' notebook.
The arithmetic grouping does not relabel any record or minute.
"""
from collections import Counter

from traffic_anomaly import _release_csv as csv
from traffic_anomaly.release_minute_contract import _same

from . import gate_profile, gate_rate_evidence

_ERROR = 'GATE_WITNESS_COUNTS_MISMATCH'


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _compare(fields, profile, evidence):
    old, cfg, audit, author = evidence
    result, prior = audit['actual_result'], old['minute_audit']
    gate_profile.require_reviewed(profile)
    _require(_same(gate_profile._author(old, audit, author), profile['source_evidence']))
    pairs, classes = gate_profile._vocabulary(cfg, result)
    _require(_same(classes, profile['row_classes']) and pairs == profile['observed_label_category_pairs'])
    _require(gate_profile._pairs(prior['label_category_counts']) ==
             gate_profile._pairs(result['label_category_counts']))

    # Both nonfinite rates occur on the same zero-duration records. This
    # existing check binds the five distinct affected minutes and both fields.
    positions = gate_rate_evidence.validate(old, cfg, result)
    daily, labels = [], Counter()
    for resource, original, baseline, current, notebook in zip(
            profile['resources'], old['release_record_profile']['files'], prior['files'],
            result['files'], author['files'], strict=True):
        _require(gate_profile._pairs(baseline['label_category_counts']) ==
                 gate_profile._pairs(current['label_category_counts']))
        counts = current['source_labels']
        _require(_same(notebook['rows'], resource['rows']) and _same(notebook['labels'], counts)
                 and _same(notebook['attempted_categories'], current['source_attempted_categories']))
        attempts = sum(counts.get(label, 0) for label in csv._ATTEMPTED_LABELS)
        affected = original['source_field_issue_rows']
        cells = sum(v['nonfinite'] for v in original['fields'].values())
        _require(cells == 2 * affected and attempts == resource['rows'] - notebook['attempted_categories']['-1'])
        daily.append(dict(day=notebook['day'], rows=resource['rows'], attempted=attempts,
                          nonfinite_cells=cells, affected_rows=affected))
        labels.update(counts)

    # Two allowed Attempted names are absent in this release. Never create
    # zero-count classes or infer that an unobserved label is invalid.
    _require(_same(dict(labels), result['source_labels']) and len(labels) == 27)
    totals = {k: sum(day[k] for day in daily) for k in ('rows', 'attempted', 'nonfinite_cells', 'affected_rows')}
    grouped = {name: labels[name] for name in csv._ATTACK_LABELS}
    grouped['BENIGN_WITH_ATTEMPTED'] = labels['BENIGN'] + totals['attempted']
    _require(_same(fields['classes'], grouped) and len(grouped) == 16
             and _same(fields['rows'], totals['rows']) and totals['rows'] == profile['source_rows'] == sum(grouped.values())
             and _same(fields['attempted_to_benign'], totals['attempted']) and totals['attempted'] == classes['attempted']
             and _same(fields['nonfinite_cells'], totals['nonfinite_cells'])
             and totals['affected_rows'] == len(positions))
    return dict(matched_groups=len(grouped), **totals, original_benign=labels['BENIGN'],
                grouped_benign=grouped['BENIGN_WITH_ATTEMPTED'], observed_labels=len(labels), daily=daily)


def compare(fields, profile, evidence) -> dict:
    """Compare aggregate units only. Source binding belongs to the calling report."""
    try:
        return _compare(fields, profile, evidence)
    except (ValueError, KeyError, IndexError, TypeError, ArithmeticError, AttributeError):
        raise ValueError(_ERROR) from None
