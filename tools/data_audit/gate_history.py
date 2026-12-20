"""Disclose normal-history bounds on common test minutes, using aggregates only."""
from __future__ import annotations

from traffic_anomaly.release_minute_contract import _same

from . import gate_history_bounds, gate_profile, gate_report, gate_supply

REVIEWED_SHA256 = 'd637d36595153d6ab07444e096b36f2be8faf63738d28625ad6b392d7c81f685'
_ERROR = 'GATE_HISTORY_UNAVAILABLE'


def _require(condition):
    if not condition:
        raise ValueError(_ERROR)


def _total(days, ledger, observations, pairs, column):
    """Check daily counts against both input axes before adding calendar days."""
    for day, ref, segment, options in zip(days, ledger['days'], observations, pairs, strict=True):
        current, full = ref['normal'], ref['full_history_normal']
        h15 = segment['history']['15']
        short = h15['normal_eligible']
        possible = [pair[column] for pair in options]
        lo, hi = min(possible), max(possible)
        _require(0 <= lo <= hi <= h15['current_label_counts']['normal'] - current)
        _require(full <= short-hi <= short-lo <= current)
        expected = dict(day=ref['day'], current=current, full=full, affected=current-full,
                        short_only=[lo, hi], near=[current-short+lo, current-short+hi],
                        far_only=[short-hi-full, short-lo-full])
        _require(_same(day, expected))
    result = {key: sum(day[key] for day in days) for key in ('current', 'full', 'affected')}
    for key in ('near', 'far_only'):
        result[key] = [sum(day[key][i] for day in days) for i in (0, 1)]
    test = ledger['stages']['test']
    _require(result['current'] == test['eligible_normal'] == test['normal']
             and result['full'] == test['full_history_normal'])
    return result


def _report():
    profile, evidence = gate_profile.report_and_evidence()
    gate_profile.require_reviewed(profile)
    audit = evidence[2]
    source = audit['actual_result']
    supply = gate_supply._summarize(audit)
    _require(profile['evidence_lf_sha256']['2026-10-24-c17-g13u-audit.json']
             == supply['source_sha256'] == gate_supply._DIGEST)
    days, pairs = gate_history_bounds._with_pairs(audit)
    _require(set(days) == set(supply['policies']) == {'P_U', 'P_B', 'P_A'}
             and _same(days['P_U'], days['P_A']))
    test = [s for s in profile['segments'] if s['role'] == 'test']
    common = sum(s['h30'] for s in test)
    _require(len(test) == len(pairs) == 4)
    view = {}
    for name, ledger in supply['policies'].items():
        observations = [s for s in source['policies'][name]['segments'] if s['role'] == 'test']
        _require(common == ledger['stages']['test']['common'])
        view[name] = _total(days[name], ledger, observations, pairs, int(name == 'P_B'))
    # Only Thursday has uncertain joint endpoints in this snapshot. Do
    # not imply independent extrema for the nested policy populations.
    _require(all(len(opts) == 1 for j, opts in enumerate(pairs) if j != 2)
             and days['P_U'][2]['day'] == days['P_B'][2]['day'] == '2017-07-06')
    return dict(schema='G13U_TEST_HISTORY_V1', scope='PUBLISHED_NORMAL_HISTORY_COUNTS_ONLY',
                profile_sha256=profile['profile_sha256'], supply_sha256=supply['source_sha256'],
                gate='BLOCKED', execution_permitted=False, model_common_valid_minutes=None,
                model_execution='NOT_RUN', formal_experiments=supply['formal_experiments'],
                source_authentication=profile['source_authentication'], history_used_to_restrict_test=False,
                source_common_test_minutes=common, days=days, view=view,
                thursday_short_only_pairs=[list(p) for p in sorted(pairs[2])],
                pair_order=['P_U', 'P_B'], range_basis='NORMAL_RUN_AND_NESTING_CONSTRAINTS_ONLY')


def load_report() -> dict:
    return gate_report.checked(_report, REVIEWED_SHA256, _ERROR)


def main(argv=None):
    return gate_report.emit(load_report, argv, 'GATE_HISTORY')


if __name__ == '__main__':
    raise SystemExit(main())
