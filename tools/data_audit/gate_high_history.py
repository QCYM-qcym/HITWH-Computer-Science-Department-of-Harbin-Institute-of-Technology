"""Review selected high-count histories using only registered aggregates."""
from datetime import timedelta

from . import (gate_alignment, gate_cross, gate_friday, gate_profile, gate_report,
               gate_rules, gate_shift, gate_supply, gate_thursday)

REVIEWED_SHA256 = 'fab551a5562f3bd4dd07a0c4016cfa697929c682f8e45cb53f2114896f3c17ed'
_ERROR = 'GATE_HIGH_HISTORY_UNAVAILABLE'
_MINUTE = 60_000_000


def _wednesday(spans, row, high, shifts):
    # The last rule is far from the first five. It must account for every
    # affected window that even their combined envelope cannot reach.
    ordered = sorted(spans)
    if len(ordered) != 6 or not {354, 364} <= high:
        raise ValueError(_ERROR)
    earlier = ordered[:-1]
    width = max(b for a, b in earlier) - earlier[0][0]
    cap = (width + _MINUTE - 1) // _MINUTE + 31
    required = row['common_input_valid'] - row['common_normal']
    lo, hi = ordered[-1]
    first = (lo + shifts[0][0]) // _MINUTE
    last = (hi + shifts[-1][1]) // _MINUTE
    # A support of k consecutive buckets can hit at most k + 30 endpoints.
    deadline = last - (required - cap - 31)
    if not (max(b for _, b in earlier) < lo and required - cap > 31
            and 0 <= first <= deadline <= last < row['common_input_valid']
            and all(0 < 364-k <= 30 and (0 < 354-k <= 15 or 0 < 364-k <= 15)
                    for k in range(first, deadline+1))):
        raise ValueError(_ERROR)
    return dict(required_h30=required, early_cap=cap, late_first=[first, deadline],
                h30_hit=364, at_least_one_h15_hit=[354, 364])


def _report():
    clock = gate_alignment.load_report()
    joint = gate_cross.load_report()
    keys = ('profile_sha256', 'supply_sha256', 'source_authentication', 'gate',
            'execution_permitted', 'model_common_valid_minutes', 'model_execution',
            'formal_experiments', 'history_used_to_restrict_test')
    if (any(clock[k] != joint[k] for k in keys) or clock['sufficiency_established'] is not False
            or clock['history']['author_clock_assumed'] is not False):
        raise ValueError(_ERROR)
    old, _, audit, _ = gate_profile.read_evidence()
    data, fields = audit['actual_result'], gate_rules.read_fields()
    highs = {}
    for policy, item in data['policies'].items():
        group = item['high_completion']
        if group['comparison'] != 'STRICTLY_GREATER' or group['threshold'] != 1687.8:
            raise ValueError(_ERROR)
        highs[policy] = gate_supply._minutes(group['high_intervals'])
    if highs['P_A'] != highs['P_U'] or not highs['P_U'] < highs['P_B']:
        raise ValueError(_ERROR)

    def inputs(i, attacks):
        row = data['policies']['P_B']['segments'][i+2]
        axis = sorted(gate_supply._minutes(row['valid_intervals'], 30))
        if len(axis) != row['common_input_valid'] or axis[-1]-axis[0] != timedelta(minutes=len(axis)-1):
            raise ValueError(_ERROR)
        spans = gate_shift.completion_ranges(
            fields, data, old['time_only_label_blind_profile']['files'][i], i,
            axis[0], attacks_only=attacks)
        return spans, row, axis

    spans, row, axis = inputs(2, True)
    wed = _wednesday(spans, row, {i for i, t in enumerate(axis) if t in highs['P_U']},
                      clock['shift_us']['intervals'])
    thu = gate_thursday.bounds(inputs(3, False)[0], clock, data, joint)
    spans, _, axis = inputs(4, True)
    fri = gate_friday.bounds(spans, clock)
    prior, current = 105, 112
    if (axis[current] not in highs['P_U'] or axis[prior] not in highs['P_B']-highs['P_U']
            or current not in fri['earlier'] or not 0 < current-prior <= 15):
        raise ValueError(_ERROR)
    example = dict(current=axis[current].strftime('%H:%M'), prior=axis[prior].strftime('%H:%M'),
                   gap=current-prior, prior_only_in='P_B',
                   latest_explicit_lag=[current-k for k in reversed(fri['first_latest'])])
    return dict(schema='G13U_HIGH_HISTORY_V1', scope='HIGH_COUNT_HISTORY_CONSTRAINTS_ONLY',
                alignment_sha256=clock['report_sha256'], joint_sha256=joint['report_sha256'],
                shift_assumptions=clock['shift_assumptions'],
                conditional_fields=['wednesday_conditional', 'thursday.conditional',
                                    'friday_conditional', 'example.latest_explicit_lag'],
                wednesday_conditional=wed, thursday=thu, friday_conditional=fri, example=example,
                score_changes=None, **{k: clock[k] for k in (*keys, 'relabelled', 'actual_shift_us',
                                        'absolute_timezone', 'sufficiency_established')})


def load_report():
    return gate_report.checked(_report, REVIEWED_SHA256, _ERROR)


def main(argv=None):
    return gate_report.emit(load_report, argv, 'GATE_HIGH_HISTORY')


if __name__ == '__main__':
    raise SystemExit(main())
