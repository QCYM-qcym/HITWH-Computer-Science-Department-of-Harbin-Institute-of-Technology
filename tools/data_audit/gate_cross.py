"""Joint constraints from the two release audits, without author clock assumptions.

Derive counts, never a minute sequence. The warm-up assignments are only
local projections. Their multiplicities are not probabilities or evidence
that a particular full-day labelling is possible.
"""
from __future__ import annotations

from itertools import product
from math import prod

from . import (gate_cross_days, gate_cross_high, gate_cross_warm, gate_history,
               gate_history_bounds, gate_lineage, gate_profile, gate_report, gate_unresolved)

REVIEWED_SHA256 = '42a52176a1e54f9ed8479c55be900ac7b6e0aa57843676b6899493b361701818'
_ERROR = 'GATE_CROSS_UNAVAILABLE'
_KEYS = 'NATX'
BASELINE = '2026-10-23-c17-i1-audit-config.json'
BASELINE_SHA256 = '377cb2758b41d8c65ed58f4d3808824fbad172e47e9c9c9885586e2f62ce7c2d'
_LOCAL_CRLF = '46c20eab342fe49779bb89afb9e0374cde235b950f7c4bb9ed4b14a7d2edd4f3'


def _check_baseline(prior, old, config):
    # These are the same registered columns, labels, clocks and files.
    # The later audit adds separate handling for unresolved source codes.
    from traffic_anomaly.release_minute_contract import _same

    ref = config['baseline']
    _require(ref['commit'] == '6f30dfc768d3909bec1850787917b2041d67f2bd'
             and ref['config'] == old['audit_config'] == 'docs/research/' + BASELINE
             and ref['config_local_byte_sha256'] == _LOCAL_CRLF)
    _require(prior['artifact_kind'] == 'AUDIT_ONLY_NOT_PRODUCTION_OR_APPROVED_RESEARCH_PROTOCOL')
    fields = prior.keys() - {'artifact_kind'}
    _require(len(fields) == 13 and all(_same(prior[k], config[k]) for k in fields))
    return len(fields)


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _joint(options, normal, attempted_only):
    """Keep the two global occupancy margins together across all four dates."""
    _require(0 < prod(map(len, options)) <= 65536 and min(normal, attempted_only) >= 0)
    retained = [selection for selection in product(*options)
                if sum(c[0] for c in selection) == normal and sum(c[2] for c in selection) == attempted_only]
    _require(retained)
    return retained


def _remaining(day, warm):
    return tuple(day['overlap'][k] - warm[i] for i, k in enumerate(_KEYS))


def _daily(days, options, retained, segments):
    results = []
    for i, (day, counts, source) in enumerate(zip(days, options, segments, strict=True)):
        _require(day['day'] == source['day']
                 and sum(day['overlap'].values()) == source['current']['occupied']
                 and sum(day['all'].values()) == source['current']['total']
                 and sum(day['common'].values()) == source['h30']['total'])
        choices = sorted({row[i] for row in retained})
        remaining = sorted({_remaining(day, warm) for warm in choices})
        for points in remaining:
            _require(sum(points) == source['h30']['occupied']
                     and all(0 <= n <= day['common'][k] for n, k in zip(points, _KEYS, strict=True)))
        results.append(dict(day=day['day'], valid_occupied=[day['overlap'][k] for k in _KEYS],
                            warm_options=[[*opt, counts[opt]] for opt in choices],
                            common_occupied=[list(row) for row in remaining]))
    return results


def _refine(history, source, retained):
    view = {}
    for name, prior in history['view'].items():
        # The y windows counted in H15 but not H30 must be subtracted
        # before comparing the two counts on the same test population.
        short = sum(row['history']['15']['normal_eligible']
                    for row in source['policies'][name]['segments'] if row['role'] == 'test')
        y = [sum(day[4 + int(name == 'P_B')] for day in choice) for choice in retained]
        lo, hi = min(y), max(y)
        near = [prior['current'] - short + n for n in (lo, hi)]
        far = [short - prior['full'] - n for n in (hi, lo)]
        for field, pair in (('near', near), ('far_only', far)):
            _require(prior[field][0] <= pair[0] <= pair[1] <= prior[field][1])
        _require(near[0] + far[1] == near[1] + far[0] == prior['affected'])
        view[name] = dict(prior, near=near, far_only=far)
    _require(view['P_U'] == view['P_A'])
    return view


def _report():
    profile, (old, cfg, audit, _) = gate_profile.report_and_evidence()
    gate_profile.require_reviewed(profile)
    source = audit['actual_result']
    shared = _check_baseline(gate_profile._read_pinned(BASELINE, BASELINE_SHA256), old, cfg)
    lineage = gate_lineage.load_report()
    protocol = gate_unresolved.load_report()
    history = gate_history.load_report()
    for evidence in (lineage, protocol, history):
        _require(evidence['profile_sha256'] == profile['profile_sha256']
                 and evidence['supply_sha256'] == history['supply_sha256'])
    days = gate_cross_days.days(old, cfg, source)
    _, pairs = gate_history_bounds._with_pairs(audit)
    _require(len(days) == len(pairs) == 4)
    occupancy, composition = protocol['occupancy'], protocol['composition']
    normal = occupancy['policies']['P_U']['normal_occupied']
    only = composition['added_normal_occupied']
    warm_n = sum(row['overlap']['N'] for row in days) - normal
    warm_t = sum(row['overlap']['T'] for row in days) - only
    options = [gate_cross_warm.candidates(row, p) for row, p in zip(days, pairs, strict=True)]
    retained = _joint(options, warm_n, warm_t)
    daily = _daily(days, options, retained, occupancy['segments'][3:])

    # Sum only across jointly admissible days, never combine independent extrema.
    common = set()
    for choice in retained:
        rows = [_remaining(row, warm) for row, warm in zip(days, choice, strict=True)]
        common.add(tuple(map(sum, zip(*rows, strict=True))))
    pu = set()
    for n, a, t, x in common:
        _require(n == normal and t == only and n+a+t+x == protocol['view']['test_occupied']
                 and a+x == composition['attack_occupied']['P_B']
                 and a+t+x == composition['attack_occupied']['P_A'])
        for field, value in (('attack', a), ('unknown', t+x)):
            lower, upper = composition['pu_aggregate_bounds'][field]
            _require(lower <= value <= upper)
        pu.add((a, t+x))
    _require(len(pu) > 1)  # No exact P_U split is certified for this release.
    high = gate_cross_high.summarize(source)
    _require(high['friday']['added_occupied'] == composition['added_high_normal_occupied'])
    bindings = dict(lineage=lineage['report_sha256'], occupancy=protocol['report_sha256'],
                    history=history['report_sha256'])
    return dict(schema='G13U_JOINT_MINUTES_V1', scope='TWO_PUBLISHED_AGGREGATES_LOCAL_CONSTRAINTS',
                profile_sha256=profile['profile_sha256'], supply_sha256=history['supply_sha256'],
                gate='BLOCKED', execution_permitted=False, model_common_valid_minutes=None,
                model_execution='NOT_RUN', formal_experiments=history['formal_experiments'],
                source_authentication=profile['source_authentication'], inputs=bindings,
                i1_config_sha256_lf=BASELINE_SHA256, shared_config_fields=shared,
                author_clock_assumed=False, history_used_to_restrict_test=False,
                class_order=list(_KEYS), warm_columns=[*_KEYS, 'y_u', 'y_b', 'local_count'],
                warm_normal_occupied=warm_n, warm_attempted_only_occupied=warm_t,
                scenarios=len(retained), days=daily, common_occupied=list(map(list, sorted(common))),
                pu_order=['attack', 'unknown'], pu_pairs=list(map(list, sorted(pu))),
                attack_occupied=None, unknown_occupied=None, high=high, view=_refine(history, source, retained))


def load_report() -> dict:
    return gate_report.checked(_report, REVIEWED_SHA256, _ERROR)


def main(argv=None):
    return gate_report.emit(load_report, argv, 'GATE_CROSS')


if __name__ == '__main__':
    raise SystemExit(main())
