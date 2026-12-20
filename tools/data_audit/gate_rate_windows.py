"""Overlap of unused-rate flags with source windows. No input records or filtering."""
from __future__ import annotations

from collections import Counter

from . import gate_occupancy, gate_profile, gate_rate_evidence, gate_report, gate_supply

REVIEWED_SHA256 = '55b3aaec2d07632a2ae0b704227c189815a5d78055af550d0c399a47bc8a4962'
_ERROR = 'GATE_RATE_WINDOWS_UNAVAILABLE'


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _windows(runs, marked):
    """All counts use identical H30-ready endpoints, including the H15 comparison."""
    short, long = (gate_occupancy._past(runs, marked, n) for n in (15, 30))
    current = marked.intersection(long)
    near = {t for t in long if short[t]}
    past = {t for t in long if long[t]}
    _require(near <= past)
    affected = current | past
    counts = Counter(str(n + (t in current)) for t, n in long.items())
    return affected, dict(common=len(long), current=len(current), h15=len(current | near),
                          h30=len(affected), past30=len(past), past30_unmarked=len(past-current),
                          h30_by_count=dict(counts))


def _report():
    profile, (old, cfg, audit, _) = gate_profile.report_and_evidence()
    gate_profile.require_reviewed(profile)
    result = audit['actual_result']
    supply = gate_supply._summarize(audit)
    _require(profile['evidence_lf_sha256']['2026-10-24-c17-g13u-audit.json']
             == supply['source_sha256'] == gate_supply._DIGEST)
    marks = set(gate_rate_evidence.validate(old, cfg, result))
    rows, test, test_hits, cal_indices = [], Counter(), set(), []
    for spec, segment, prior in zip(profile['segments'], result['policies']['P_U']['segments'],
                                    old['minute_audit']['conditional']['P_U']['segments'], strict=True):
        runs = segment['valid_intervals']
        hits, counts = _windows(runs, marks)
        _require(counts['common'] == spec['h30'] == segment['common_input_valid'])
        legacy = gate_supply._minutes(prior['valid_intervals'])
        rows.append(dict(id=spec['id'], **counts, g12_valid_marked=len(marks & legacy)))
        if spec['role'] == 'test':
            test_hits.update(hits)
            test.update({k: v for k, v in counts.items() if k != 'h30_by_count'})
        if spec['role'] == 'calibration':
            endpoints = sorted(gate_supply._minutes(runs, 30))
            _require(all(len(endpoints) == ledger['stages']['calibration']['eligible_normal']
                         for ledger in supply['policies'].values()))
            cal_indices = [j for j, t in enumerate(endpoints) if t in marks]
    _require(sum(row['current'] for row in rows) == len(marks) and len(test_hits) == test['h30'])
    high = {p: len(test_hits & gate_supply._minutes(g['high_completion']['high_intervals']))
            for p, g in result['policies'].items()}
    # Quantile ranks only, no source-derived scores, thresholds or alarms.
    return dict(schema='G13U_UNUSED_RATE_WINDOWS_V1', scope='PUBLISHED_COMMON_WINDOW_OVERLAP_ONLY',
                profile_sha256=profile['profile_sha256'], supply_sha256=supply['source_sha256'],
                gate='BLOCKED', execution_permitted=False, model_common_valid_minutes=None,
                model_execution='NOT_RUN', formal_experiments=supply['formal_experiments'],
                source_authentication=profile['source_authentication'], filter_executed=False,
                score_calibration=result['score_calibration'], alarm_change=None,
                segments=rows, test=dict(test), test_h30_high=high, calibration_indices=cal_indices,
                calibration_ranks=gate_supply._q99(supply['calibration']['n']))


def load_report() -> dict:
    return gate_report.checked(_report, REVIEWED_SHA256, _ERROR)


def main(argv=None):
    return gate_report.emit(load_report, argv, 'GATE_RATE_WINDOWS')


if __name__ == '__main__':
    raise SystemExit(main())
