"""Necessary relative-clock constraints from published summaries. No row access."""
from datetime import datetime

from . import gate_prefix, gate_profile, gate_report, gate_rules, gate_shift

REVIEWED_SHA256 = '2face40f169528211bd5c323f833ce4e8ea20289c52410b0176a4640f69407f6'
_ERROR = 'GATE_ALIGNMENT_UNAVAILABLE'
_MINUTE = 60_000_000


def _report():
    rules = gate_rules.load_report()
    table = gate_rules.read_fields()
    i1, _, audit, _ = gate_profile.read_evidence()
    history = gate_prefix.derive()
    if (history['author_clock_assumed'] is not False or rules['relabelled'] is not False
            or rules['table_sha256_lf'] != gate_rules.TABLE_SHA256):
        raise ValueError(_ERROR)

    def ranges(day, origin, attacks=False):
        return gate_shift.completion_ranges(
            table, audit['actual_result'], i1['time_only_label_blind_profile']['files'][day],
            day, datetime.fromisoformat(history[origin]), attacks_only=attacks)

    tue = ranges(1, 'tuesday_origin')
    fri = ranges(4, 'friday_origin')
    explicit = ranges(4, 'friday_origin', attacks=True)
    if (len(tue), len(fri), len(explicit)) != (5, 5, 4):
        raise ValueError(_ERROR)
    # Shifts add to the rule clock. For a known non-normal minute k, the
    # earliest possible completion must be <= (k+1)*M - 1 on the integer grid.
    start = history['friday_first_non_normal']
    tue_upper = (history['tuesday_first_non_normal'] + 1) * _MINUTE - 1 - min(a for a, _ in tue)
    fri_upper = (start + 1) * _MINUTE - 1 - min(a for a, _ in fri)
    lo = history['friday_last_non_normal_at_least'] * _MINUTE - max(b for _, b in fri)
    hi = min(tue_upper, fri_upper)
    scan = gate_shift.scan(explicit, lo, hi, start, history['friday_endpoints'],
                           30, history['friday_required_h30'])
    whole = [k for a, b in scan['intervals']
             for k in range(-(-a // _MINUTE), b // _MINUTE + 1)]
    shared = ('profile_sha256', 'gate', 'execution_permitted', 'model_common_valid_minutes',
              'model_execution', 'formal_experiments', 'source_authentication', 'relabelled',
              'archive_to_generator_binding', 'row_level_equivalence')
    return dict(schema='G13U_RELATIVE_CLOCK_V1',
                scope='HISTORY_PREFIX_AND_NECESSARY_SHIFT_BOUNDS_ONLY',
                rules_sha256=rules['report_sha256'], rule_commit=table['commit'],
                supply_sha256=gate_profile.PINS['2026-10-24-c17-g13u-audit.json'],
                duration_source_sha256_lf=gate_profile.PINS['2026-10-23-c17-i1-payload-audit.json'],
                history=history, history_used_to_restrict_test=False,
                shift_assumptions=['SAME_DAY_FINAL_PAIR_FROM_REVIEWED_INCLUSIVE_START_RULE',
                                   'MICROSECOND_GRID_DAY_DURATION_EXTREMA_AND_END_BUCKET_PRESERVED',
                                   'ONE_INTEGER_MICROSECOND_SHIFT_ADDED_TO_ALL_RULE_TIMES',
                                   'EXPLICIT_ATTACK_ONLY_FOR_P_B_H30'],
                shift_us=dict(coarse=[lo, hi], tuesday_upper=tue_upper, friday_upper=fri_upper,
                              explicit_friday_calls=len(explicit), **scan),
                whole_minutes=whole, sufficiency_established=False, actual_shift_us=None,
                absolute_timezone=None, export_lag_us=None,
                **{key: rules[key] for key in shared})


def load_report():
    return gate_report.checked(_report, REVIEWED_SHA256, _ERROR)


def main(argv=None):
    return gate_report.emit(load_report, argv, 'GATE_ALIGNMENT')


if __name__ == '__main__':
    raise SystemExit(main())
