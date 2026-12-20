"""Check the tightened ranges without opening a flow or assuming author clocks."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pytest

from tools.data_audit import gate_cross as cross, gate_view


@pytest.fixture(scope='module')
def report():
    return cross.load_report()


def test_joint_report_fixed_identity_and_gate(report, capsys):
    assert report['gate'] == 'BLOCKED' and report['execution_permitted'] is False
    assert report['model_execution'] == report['formal_experiments'] == 'NOT_RUN'
    assert report['model_common_valid_minutes'] is None
    assert report['source_authentication'] == 'NOT_AUTHENTICATED'
    assert report['author_clock_assumed'] is False
    assert report['history_used_to_restrict_test'] is False
    assert report['attack_occupied'] is report['unknown_occupied'] is None
    assert cross.main([]) == 0
    path = Path(__file__).resolve().parents[2] / 'docs/research/2026-12-21-joint-minute-counts.json'
    body = capsys.readouterr().out
    assert body == path.read_text(encoding='utf8') and len(body) < 16384
    parsed = json.loads(body)
    assert parsed == report
    digest = parsed.pop('report_sha256')
    assert digest == sha256(json.dumps(parsed, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def test_tuesday_two_mixed_positions_cannot_vary_independently(report):
    # After the six N, one T and one N, there are four occupied
    # and three clear positions. Choose two for X. Both are part of A+X.
    from itertools import combinations
    from collections import Counter
    solutions = Counter(sum(x) for x in combinations([1, 0, 1, 0, 1, 0, 1], 2))
    assert solutions == {0: 3, 1: 12, 2: 6}
    day = report['days'][0]
    assert day['warm_options'] == [[14, 2, 1, 2, 6, 8, 6], [14, 3, 1, 1, 6, 8, 12],
                                   [14, 4, 1, 0, 6, 8, 3]]
    assert day['common_occupied'] == [[184, 61, 0, 4], [184, 62, 0, 3], [184, 63, 0, 2]]
    assert all(row[1] + row[3] == 65 for row in day['common_occupied'])


def test_joint_totals_and_thursday_warmup(report):
    _, wed, thu, fri = report['days']
    assert [day['common_occupied'] for day in (wed, thu, fri)] == [
        [[223, 14, 4, 23]], [[178, 23, 5, 28]], [[35, 35, 148, 22]]]
    assert thu['warm_options'] == [[10, 0, 0, 7, 0, b, count]
                                   for b, count in enumerate((1764, 180, 72))]
    assert report['warm_normal_occupied'] == 59 and report['warm_attempted_only_occupied'] == 1
    assert report['common_occupied'] == [[620, 133, 157, 77], [620, 134, 157, 76], [620, 135, 157, 75]]
    assert report['pu_pairs'] == [[133, 234], [134, 233], [135, 232]]
    assert all(sum(x) == 987 for x in report['common_occupied'])
    assert report['scenarios'] == 9
    assert report['view']['P_U'] == report['view']['P_A'] == dict(
        current=1128, affected=336, full=792, near=[231, 231], far_only=[105, 105])
    assert report['view']['P_B'] == dict(
        current=1421, affected=465, full=956, near=[294, 296], far_only=[169, 171])
    assert report['high']['friday']['benign_min'] == 6371


def test_preserve_correlations_including_global_marginal():
    # The two dates can trade off. Taking each day's maximum alone is wrong.
    a, b = (1, 0, 0, 0, 1, 1), (0, 1, 0, 0, 0, 1)
    assert set(cross._joint([{a: 1, b: 1}, {b: 1, a: 1}], 1, 0)) == {(a, b), (b, a)}
    for impossible in (0, 1):
        with pytest.raises(ValueError):
            cross._joint([{a: 1}, {a: 1}], impossible, 0)
    with pytest.raises(ValueError):
        cross._joint([{a: 1, b: 1}] * 24, 12, 0)


@pytest.mark.parametrize('change', ['labels', 'time', 'expected_inputs', 'missing', 'extra', 'ref', 'config_id'])
def test_i1_policy_and_clock_must_match_the_reaudit(change):
    from tools.data_audit import gate_profile

    old, config, _, _ = gate_profile.read_evidence()
    prior = gate_profile._read_pinned(cross.BASELINE, cross.BASELINE_SHA256)
    assert cross._check_baseline(prior, old, config) == 13
    if change in ('labels', 'time', 'expected_inputs'):
        prior[change] = {}
    elif change == 'missing':
        del prior['columns']
    elif change == 'extra':
        prior['unreviewed'] = ''
    elif change == 'ref':
        config['baseline']['config_local_byte_sha256'] = '0' * 64
    else:
        old['audit_config'] = 'example.json'
    with pytest.raises(ValueError):
        cross._check_baseline(prior, old, config)


def test_changed_i1_config_cannot_reuse_a_reviewed_report(monkeypatch):
    from tools.data_audit import gate_profile

    read = gate_profile._read_pinned

    def fake(name, digest):
        result = read(name, digest)
        if name == '2026-10-23-c17-i1-audit-config.json':
            result['labels']['normal'] = []
        return result

    monkeypatch.setattr(gate_profile, '_read_pinned', fake)
    with pytest.raises(ValueError, match='^GATE_CROSS_UNAVAILABLE$'):
        cross.load_report()


def test_no_argument_no_echo(monkeypatch, capsys):
    monkeypatch.setattr(cross, '_report', lambda: pytest.fail('unexpected evidence read'))
    assert cross.main(['private-marker.csv']) == 2
    assert capsys.readouterr() == ('', 'GATE_CROSS_NO_ARGUMENTS_EXPECTED\n')
    monkeypatch.setattr(cross, '_report', lambda: (_ for _ in ()).throw(ValueError('private-marker')))
    assert cross.main([]) == 2
    assert capsys.readouterr() == ('', 'GATE_CROSS_UNAVAILABLE\n')


@pytest.mark.parametrize('field, value', [
    ('gate', 'PASS'), ('model_common_valid_minutes', 1831), ('history_used_to_restrict_test', True),
    ('author_clock_assumed', True), ('attack_occupied', 134), ('pu_pairs', [[134, 233]]),
    ('source_authentication', 'VERIFIED'), ('report_sha256', 'c' * 64)])
def test_page_fails_closed_if_aggregate_or_scope_changes(monkeypatch, report, field, value):
    changed = deepcopy(report)
    changed[field] = value
    monkeypatch.setattr(cross, 'load_report', lambda: changed)
    with pytest.raises(ValueError):
        gate_view.render()
