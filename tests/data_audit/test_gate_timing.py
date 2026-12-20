"""Check logical packet-clock bounds without row data or release timestamps."""
from bisect import bisect_left
from datetime import datetime, timedelta
import json
from pathlib import Path

import pytest

from tools.data_audit import gate_profile, gate_timing as timing, gate_unresolved


def test_snapshot_is_conditional_and_aggregate_only(capsys):
    assert timing.main([]) == 0
    got = capsys.readouterr()
    assert not got.err
    assert got.out == (gate_profile.ROOT / '2026-12-21-release-timing.json').read_text(encoding='utf8')
    r = json.loads(got.out)
    assert r.pop('report_sha256') == timing.REVIEWED_SHA256 == gate_profile._profile_digest(r)
    assert r['scope'] == 'CONDITIONAL_PACKET_CLOCK_ONLY'
    assert r['occupancy_sha256'] == gate_unresolved.REVIEWED_SHA256
    assert r['gate'] == 'BLOCKED' and r['execution_permitted'] is False
    assert r['model_execution'] == r['formal_experiments'] == 'NOT_RUN'
    assert r['model_common_valid_minutes'] is None
    assert r['generator_commit_binding'] is r['export_delay_us'] is r['score_changes'] is None
    assert r['unresolved_rows'] == 1510 and r['timeout']['later_trigger_min'] == 1454
    assert r['common_test_minutes'] == 1831 and r['test_occupied'] == 987
    assert r['common_with_trigger_min'] == 942
    assert r['crossing']['daily_h30_min'] == [2, 4, 3, 5]
    assert r['crossing']['h30_min'] == 14


def test_only_registered_aggregate_documents(monkeypatch):
    original = Path.open
    seen = set()

    def guarded(path, mode='r', *args, **kw):
        assert path.parent == gate_profile.ROOT and path.name in gate_profile.PINS and mode == 'rb'
        seen.add(path.name)
        return original(path, mode, *args, **kw)

    monkeypatch.setattr(Path, 'open', guarded)
    timing.load_report()
    assert seen == set(gate_profile.PINS)


@pytest.mark.parametrize('key,changed', [
    ('assumptions', []), ('reference_commit', '0' * 40), ('export_delay_us', 0),
    ('score_changes', 14), ('generator_commit_binding', 'assumed'), ('common_with_trigger_min', 942.0),
    ('common_test_minutes', True), ('gate', 'PASS'), ('execution_permitted', True),
    ('model_common_valid_minutes', 1831), ('source_authentication', 'VERIFIED')
])
def test_no_promotion_or_silent_type_change(monkeypatch, capsys, key, changed):
    fields = timing._report()
    fields[key] = changed
    monkeypatch.setattr(timing, '_report', lambda: fields)
    assert timing.main([]) == 2
    got = capsys.readouterr()
    assert not got.out and got.err == 'GATE_TIMING_UNAVAILABLE\n'


def test_no_caller_input_or_echo(capsys):
    assert timing.main(['private']) == 2
    got = capsys.readouterr()
    assert not got.out and got.err == 'GATE_TIMING_NO_ARGUMENTS_EXPECTED\n'


def _independent_floor(old, g, index, h, gap):
    """Minimize delayed rows by scheduling first packets, not trigger slots.

    Retain the earliest possible next start for each cost. A retained row
    can end anywhere in an occupied bucket. Ignore all other keys, duration
    minima and per-bucket capacities. These relaxations can only lower cost.
    """
    day = old['time_only_label_blind_profile']['files'][index]
    keys = old['protocol0_investigation']['reference_identity_orientation_crosscheck']['files']
    count = keys[index]['counts']['reverse_public_reference_id']
    origin = datetime.fromisoformat(day['min_start'])
    minute = 60_000_000

    def us(x):
        return (datetime.fromisoformat(x) - origin) // timedelta(microseconds=1)

    last = g['policies']['P_U']['segments'][index + 2]['valid_intervals'][-1]
    left, right = us(last['start']) + h * minute, us(last['end'])
    assert right == us(old['candidate_registration']['segments'][index + 2]['end'])
    assert right <= us(day['max_end_under_us'])
    suffix = g['files'][index]['unresolved']['excluded_reasons'].get('outside_candidate_ranges', 0)
    slots = sorted(t for v in g['unresolved']['all_source']['occupied_intervals']
                   if v['start'][:10] == day['min_start'][:10]
                   for t in range(us(v['start']), us(v['end']), minute))
    latest = us(day['max_start'])
    state = {0: 0}
    for j in range(count):
        new = {}
        for cost, earliest in state.items():
            for m in slots[bisect_left(slots, earliest - minute + 1):]:
                if m >= right and j < count - suffix:
                    break
                start = max(earliest, m - day['duration_raw_max'])
                if start > latest - (count - j - 1) * gap:
                    break
                # Allow a fictitious earliest trigger for the final row.
                # EOF is already beyond the target, so this cannot overcount.
                following = start + gap
                total = cost + int(left <= m < right and following >= m + minute)
                new[total] = min(new.get(total, following), following)
                if total == cost:  # Later slots cannot improve on this state.
                    break
        assert new
        state = new
    return min(state)


@pytest.mark.parametrize('step', [119_999_999, 120_000_001])
def test_independent_schedule_matches_all_twelve_bounds(step):
    old, _, audit, _ = gate_profile.read_evidence()
    result = timing.load_report()['crossing']
    for key, history in [('current', 0), ('h15', 15), ('h30', 30)]:
        bounds = [_independent_floor(old, audit['actual_result'], i, history, step) for i in range(1, 5)]
        assert bounds == [d[key]['crossing_min'] for d in result['days']]
        assert sum(bounds) == result[key + '_min']


def test_allowing_distinct_daily_timeouts_weakens_the_floor():
    # Negative control only. This does not modify the checked assumptions.
    # With per-day settings the only forced crossing in this relaxation is
    # on Wednesday, the day reaching the global maximum retained duration.
    from tools.data_audit import gate_crossing

    old, _, audit, _ = gate_profile.read_evidence()
    g = audit['actual_result']
    days = old['time_only_label_blind_profile']['files']
    keys = old['protocol0_investigation']['reference_identity_orientation_crosscheck']['files']
    relaxed = []
    for i in range(1, 5):
        j = i + 2
        gap = days[i]['duration_raw_max'] + 1
        spec = old['candidate_registration']['segments'][j]
        day = gate_crossing._day(j, spec['id'], days[i], keys[i], g['files'][i],
                                 spec, g, timedelta(microseconds=gap))
        floor = _independent_floor(old, g, i, 30, gap)
        assert day['h30']['crossing_min'] == floor
        relaxed.append(floor)
    assert relaxed == [0, 4, 0, 0]
