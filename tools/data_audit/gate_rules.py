"""Offline review of the author documentation, two code revisions and published counts.

No notebook or source row is needed at runtime. See gate_rule_calls for the
separate, non-executing extraction check. Never use the rule clocks to relabel.
"""
from __future__ import annotations

from collections import Counter

from . import gate_profile, gate_report, gate_rule_clocks, gate_rule_pairs, gate_supply

TABLE = '2026-12-21-author-rule-fields.json'
TABLE_SHA256 = '1688e79a96d98e0305a5362feab52dcc0f3d229ccd5ad1b6a669c71e8ff0b686'
REVIEWED_SHA256 = '939c8a6c0af835ed293e2c8bf9d85c11a8e681dda13a3bf3ef56294642669ff2'
_ERROR = 'GATE_RULES_UNAVAILABLE'


def read_fields():
    return gate_profile._read_pinned(TABLE, TABLE_SHA256)


def _bind(table, author):
    current, previous = author['author_notebook'], author['previous_notebook']
    if not (table['schema'] == 'C17_AUTHOR_RULE_FIELDS_V1'
            and table['scope'] == 'STATIC_RULE_METADATA_ONLY_NO_TRAFFIC_OR_FILTER_OPERANDS'
            and table['explanation_url'] == 'https://intrusion-detection.distrinet-research.be/CNS2022/CICIDS2017.html'
            and table['repository'] == 'https://github.com/' + current['repository']
            and table['path'] == current['path'] and previous['same_path_as_author_notebook'] is True
            and table['call_fields'] == ['day', 'label', 'category', 'start_ns', 'end_ns',
                                         'payload_filter', 'additional_filters']
            and table['web_fields'] == ['section', 'label', 'category', 'display_start', 'unix_start',
                                        'display_end', 'unix_end']
            and all(table[k] == current[k] and table['previous_'+k] == previous[k] for k in ('blob', 'commit'))):
        raise ValueError(_ERROR)


def _changes(current, previous, result):
    # Compare only the selected fields. Multiple calls can cover the same pair.
    c, p = (Counter(map(tuple, group)) for group in (current, previous))
    change = dict(previous_only=(p-c).total(), current_only=(c-p).total(), shared=(c&p).total())
    former = {tuple(row[1:3]) for row in previous}
    observed = gate_profile._pairs(result['label_category_counts'])
    absent = [dict(label=k, category=v, rows=n) for (k, v), n in sorted(observed.items())
              if (k, v) != ('BENIGN', '-1') and (k, v) not in former]
    return change, absent


def _report():
    profile, (old, config, audit, author) = gate_profile.report_and_evidence()
    gate_profile.require_reviewed(profile)
    table = read_fields()
    _bind(table, author)
    result, limits = audit['actual_result'], author['limitations']
    supply = gate_supply._summarize(audit)
    current, previous = table['calls'], table['previous']
    published = gate_rule_pairs.summarize(old, config, result, current)
    change, absent = _changes(current, previous, result)
    return dict(schema='G13U_AUTHOR_RULE_COMPATIBILITY_V1', scope='STATIC_AUTHOR_RULE_COMPATIBILITY_ONLY',
                profile_sha256=profile['profile_sha256'], table_sha256_lf=TABLE_SHA256,
                gate='BLOCKED', execution_permitted=False, model_common_valid_minutes=None,
                model_execution=limits['model_execution'], formal_experiments=supply['formal_experiments'],
                source_authentication=profile['source_authentication'], relabelled=False,
                archive_to_generator_binding=limits['archive_to_generator_binding'],
                row_level_equivalence=limits['row_level_equivalence'],
                current=gate_rule_clocks.compare(table['web'], current),
                previous=gate_rule_clocks.compare(table['web'], previous),
                published=published, changed_call_rows=change, absent_in_previous=absent)


def load_report() -> dict:
    return gate_report.checked(_report, REVIEWED_SHA256, _ERROR)


def main(argv=None):
    return gate_report.emit(load_report, argv, 'GATE_RULES')


if __name__ == '__main__':
    raise SystemExit(main())
