"""Describe unresolved-channel occupancy in the reviewed public aggregate only.

Use python -m tools.data_audit.gate_unresolved with no arguments. No CSV,
model, source path, inference about the physical protocol or trial approval.
"""
from __future__ import annotations

from datetime import datetime
import json
import sys

from . import gate_occupancy, gate_profile, gate_supply

REVIEWED_SHA256 = '2a19ff6a23917f4007505c297a5de05efed060cfd3cab8d50721250ee3a130ad'
_ERROR = 'GATE_UNRESOLVED_UNAVAILABLE'


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _composition(occupancy, supply):
    """Set constraints on the same common minutes, not estimated outcomes."""
    by_policy = occupancy['policies']
    u, b, a = (by_policy[k] for k in ('P_U', 'P_B', 'P_A'))
    test = {k: v['stages']['test'] for k, v in supply['policies'].items()}
    hits = occupancy['test']['h30']['occupied']
    for policy, group in by_policy.items():
        _require(group['normal'] == test[policy]['normal'] == group['high'] + group['ordinary'])
        _require(group['normal_occupied'] == group['high_occupied'] + group['ordinary_occupied'])
        _require(0 <= hits - group['normal_occupied'] <= test[policy]['attack'] + test[policy]['unknown'])
    _require(test['P_B']['unknown'] == test['P_A']['unknown'] == 0)
    _require(u['normal_occupied'] == a['normal_occupied'] and u['high_occupied'] == a['high_occupied'])
    added_normal = b['normal_occupied'] - u['normal_occupied']
    added_high = b['high_occupied'] - u['high_occupied']
    excluded = supply['exclusions']['total']
    _require(0 <= added_high <= min(added_normal, excluded['high_normal']))
    _require(added_normal - added_high <= excluded['normal'] - excluded['high_normal'])
    # The occupied P_B attacks can be split between P_U attacks and
    # excluded attacks in more than one way. Bound the intersection only.
    attack_b = hits - b['normal_occupied']
    attack_a = hits - a['normal_occupied']
    _require(attack_a == attack_b + added_normal)
    lower = max(0, attack_b - excluded['attack'])
    upper = min(attack_b, test['P_U']['attack'])
    _require(0 <= lower <= upper and 0 <= attack_a - upper <= attack_a - lower <= test['P_U']['unknown'])
    return dict(attack_occupied=dict(P_U=None, P_B=attack_b, P_A=attack_a),
                unknown_occupied=dict(P_U=None, P_B=0, P_A=0),
                pu_attack_or_unknown_occupied=attack_a, added_normal_occupied=added_normal,
                added_high_normal_occupied=added_high,
                pu_aggregate_bounds=dict(attack=[lower, upper], unknown=[attack_a-upper, attack_a-lower]))


def _view(occupancy):
    test = occupancy['test']
    joint, short = test['h30'], test['h15_common']
    _require(short['total'] == joint['total'] and short['occupied'] == joint['occupied'])
    policies = {}
    for policy, group in occupancy['policies'].items():
        current = {k: group[k] for k in ('high', 'high_occupied', 'ordinary', 'ordinary_occupied')}
        current['high_clear'] = group['high'] - group['high_occupied']
        current['high_clear_with_prior'] = group['high_clear_with_past30']
        policies[policy] = current
    return dict(test_common=joint['total'], test_occupied=joint['occupied'],
                past_15=[short['past_min'], short['past_max']],
                past_30=[joint['past_min'], joint['past_max']], policies=policies)


def _check_boundaries(profile, unresolved):
    # Intersect every registered half-open clock range, including invalid
    # minutes absent from valid_intervals. Counts alone cannot locate a hit.
    all_hits = gate_supply._minutes(unresolved['all_source']['occupied_intervals'])
    for segment, row in zip(profile['segments'], unresolved['segments'], strict=True):
        left, right = (datetime.fromisoformat(segment[k]) for k in ('start', 'end'))
        _require((segment['id'], segment['role']) == (row['id'], row['role']))
        _require(gate_supply._minutes(row['occupied_intervals']) == {t for t in all_hits if left <= t < right})


def _report():
    profile, evidence = gate_profile.report_and_evidence()
    gate_profile.require_reviewed(profile)
    audit = evidence[2]
    supply = gate_supply._summarize(audit)
    _require(profile['evidence_lf_sha256']['2026-10-24-c17-g13u-audit.json']
             == supply['source_sha256'] == gate_supply._DIGEST)
    _check_boundaries(profile, audit['actual_result']['unresolved'])
    occupancy = gate_occupancy.summarize(audit, supply)
    return dict(schema='G13U_UNRESOLVED_OCCUPANCY_V1', scope='PUBLISHED_MINUTE_AGGREGATES_ONLY',
                profile_sha256=profile['profile_sha256'], supply_sha256=supply['source_sha256'],
                gate='BLOCKED', execution_permitted=False, model_common_valid_minutes=None,
                model_execution='NOT_RUN', formal_experiments=supply['formal_experiments'],
                source_authentication=profile['source_authentication'],
                physical_protocol='UNRESOLVED', occupancy=occupancy,
                composition=_composition(occupancy, supply), view=_view(occupancy))


def load_report() -> dict:
    """Bind public counts and their meaning to the reviewed projection."""
    try:
        report = _report()
        digest = gate_profile._profile_digest(report)
        _require(digest == REVIEWED_SHA256)
        return dict(report, report_sha256=digest)
    except (OSError, KeyError, TypeError, ValueError, IndexError, AttributeError, ArithmeticError, RecursionError):
        raise ValueError(_ERROR) from None


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args:
        print('GATE_UNRESOLVED_NO_ARGUMENTS_EXPECTED', file=sys.stderr)
        return 2
    try:
        print(json.dumps(load_report(), sort_keys=True, indent=2, allow_nan=False))
    except (OSError, ValueError):
        print(_ERROR, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
