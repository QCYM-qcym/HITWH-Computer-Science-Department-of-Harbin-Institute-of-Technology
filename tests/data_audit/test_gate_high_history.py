"""Independent endpoint-window checks on a minute grid. No user data."""
from datetime import datetime, timedelta
from itertools import pairwise
import json

import numpy as np
import pytest

from tools.data_audit import gate_high_history as high, gate_profile, gate_rules


def _boundaries(day, origin):
    """Rebuild the unrounded source spans, without calling gate_shift."""
    i1, _, audit, _ = gate_profile.read_evidence()
    profile = i1['time_only_label_blind_profile']['files'][day]
    pairs = {(x['label'], x['attempted_category'])
             for x in audit['actual_result']['files'][day]['label_category_counts']}
    epoch = (origin - datetime(1970, 1, 1)) // timedelta(microseconds=1)
    for name, label, code, start, end, *_ in gate_rules.read_fields()['calls']:
        if (name + '.csv' == profile['file'] and (label, code) in pairs
                and (day == 3 or code == '-1')):
            yield ((int(start) + 999) // 1000 + profile['duration_raw_min'] - epoch,
                   int(end) // 1000 + profile['duration_raw_max'] - epoch)


def _projections(day, origin, n):
    # Compare both ends of every constant cell on the published delta grid.
    spans = list(_boundaries(day, origin))
    m = 60_000_000
    for lo, hi in [(-542903729, -512117092), (-492216553, 7161726)]:
        cuts = {lo, hi + 1}
        for a, b in spans:
            for t in (a, b):
                for k in range(-30, n + 1):
                    if lo < k * m - t <= hi:
                        cuts.add(k * m - t)
        for x, y in pairwise(sorted(cuts)):
            for delta in (x, y - 1):
                hits = np.zeros(n, dtype=int)
                for a, b in spans:
                    hits[max(0, (a+delta)//m):max(0, (b+delta)//m+1)] = 1
                yield hits


def _max_affected(hits, left, right):
    removed = hits.copy()
    removed[left:right+1] = 0
    # Count endpoints i with a hit in [i-30, i], clipped to the common axis.
    return np.count_nonzero(np.convolve(removed, np.ones(31, dtype=int))[:len(hits)])


def test_independent_interval_removal_oracle():
    result = high.load_report()
    assert result['wednesday_conditional']['late_first'] == [348, 363]
    assert result['friday_conditional']['first_latest'] == [83, 92]
    assert result['friday_conditional']['second_latest'] == [279, 289]
    assert result['thursday']['conditional']['clean'] == [134, 147, 249]
    for hits in _projections(2, datetime(2017, 7, 5, 12, 15), 475):
        assert _max_affected(hits, 348, 363) < 172
    for hits in _projections(3, datetime(2017, 7, 6, 12, 32), 452):
        for endpoint in (134, 147, 249):
            assert not hits[endpoint-30:endpoint+1].any()
    for hits in _projections(4, datetime(2017, 7, 7, 12, 32), 450):
        hits[:32] = 0
        assert _max_affected(hits, 83, 92) < 256
        assert _max_affected(hits, 279, 289) < 256
        assert not hits[93:113].any() and not hits[290:294].any()


def test_no_relabelling_or_time_inference(capsys):
    assert high.main([]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result == json.loads((gate_profile.ROOT / '2026-12-21-high-history.json').read_bytes())
    assert result['example'] == dict(current='14:24', prior='14:17', gap=7,
                                     prior_only_in='P_B', latest_explicit_lag=[20, 29])
    assert result['thursday']['observed']['prior_explicit_min'] == 9
    assert result['gate'] == 'BLOCKED' and result['execution_permitted'] is False
    assert result['score_changes'] is result['absolute_timezone'] is result['actual_shift_us'] is None
    assert result['history_used_to_restrict_test'] is result['relabelled'] is False
    assert high.main(['other']) == 2
    assert capsys.readouterr().err == 'GATE_HIGH_HISTORY_NO_ARGUMENTS_EXPECTED\n'


@pytest.mark.parametrize('key,wrong', [('score_changes', 1), ('relabelled', True),
                                       ('actual_shift_us', 0), ('history_used_to_restrict_test', True)])
def test_refuse_changed_conclusions(key, wrong, monkeypatch):
    body = high.load_report()
    body.pop('report_sha256')
    body[key] = wrong
    monkeypatch.setattr(high, '_report', lambda: body)
    with pytest.raises(ValueError, match='^GATE_HIGH_HISTORY_UNAVAILABLE$'):
        high.load_report()
