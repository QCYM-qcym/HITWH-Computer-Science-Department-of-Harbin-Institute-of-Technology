"""Check static compatibility only. No traffic, upstream program or network is needed."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import pytest

from tools.data_audit import gate_profile, gate_rules as rules


@pytest.fixture(scope='module')
def report():
    return rules.load_report()


def test_same_release_and_gate_no_approval(report, capsys):
    assert report['scope'] == 'STATIC_AUTHOR_RULE_COMPATIBILITY_ONLY'
    assert report['source_authentication'] == 'NOT_AUTHENTICATED'
    assert report['gate'] == 'BLOCKED' and report['execution_permitted'] is False
    assert report['model_execution'] == report['formal_experiments'] == 'NOT_RUN'
    assert report['model_common_valid_minutes'] is None
    assert report['profile_sha256'] == gate_profile.REVIEWED_PROFILE_SHA256
    assert report['archive_to_generator_binding'] == 'UNVERIFIED'
    assert report['row_level_equivalence'] == 'NOT_CHECKED' and report['relabelled'] is False
    assert rules.main([]) == 0
    text = capsys.readouterr().out
    snapshot = Path(__file__).resolve().parents[2] / 'docs/research/2026-12-21-rule-compatibility.json'
    assert snapshot.read_text(encoding='utf8') == text
    body = json.loads(text)
    assert body == report
    digest = body.pop('report_sha256')
    assert digest == sha256(json.dumps(body, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    assert digest == rules.REVIEWED_SHA256 and len(text) < 16384


def test_four_fields_are_not_full_rule_equivalence(report):
    current, previous = report['current'], report['previous']
    assert [r['rules']['common'] for r in (current, previous)] == [43, 37]
    assert [r['pairs']['common'] for r in (current, previous)] == [47, 41]
    assert [r['pairs']['calls'] for r in (current, previous)] == [51, 50]
    assert current['clock'] == previous['clock']
    assert current['clock']['exact'] == 92
    assert current['clock']['malformed'] == 3 and current['clock']['disagree'] == 9
    assert current['clock']['inverted_pairs'] == 2
    assert report['changed_call_rows'] == dict(previous_only=5, current_only=6, shared=45)
    assert report['absent_in_previous'] == [
        dict(label='DoS Slowloris - Attempted', category='5', rows=138)]


def test_daily_attempted_counts_explain_the_denominators(report):
    published = report['published']
    assert len(published['unobserved']) == 7
    assert published['totals']['observed_rule_pairs'] == 38
    assert published['totals']['observed_pairs'] == 39
    assert published['totals']['common'] == dict(u_normal=1128, u_attack=266, only_attempted=293, both=144)
    assert published['friday_attempted'] == dict(label='Botnet - Attempted', category='1', rows=4067)
    assert published['days'][-1]['common'] == dict(u_normal=67, u_attack=67, only_attempted=276, both=40)
    # Independently count simultaneous final label and category from the two public audits.
    old, _, audit, _ = gate_profile.read_evidence()
    before = gate_profile._pairs(old['minute_audit']['label_category_counts'])
    after = gate_profile._pairs(audit['actual_result']['label_category_counts'])
    assert before == after
    tbl = rules.read_fields()
    counts = Counter(tuple(x[1:3]) for x in tbl['calls'])
    assert len(counts) == 45 and len(counts.keys() & after.keys()) == 38
    assert after.keys() - counts.keys() == {('BENIGN', '-1')}
    assert counts.keys() - after.keys() == {tuple(x[1:]) for x in published['unobserved']}


def test_local_static_record_requires_the_published_lf_identity(tmp_path, monkeypatch):
    source = gate_profile.ROOT / rules.TABLE
    raw = source.read_bytes().replace(b'\r\n', b'\n')
    assert sha256(raw).hexdigest() == rules.TABLE_SHA256
    target = tmp_path / source.name
    monkeypatch.setattr(gate_profile, 'ROOT', tmp_path)
    with pytest.raises(ValueError, match='MISSING_EVIDENCE'):
        rules.read_fields()
    target.write_bytes(raw.replace(b'\n', b'\r\n'))
    assert rules.read_fields() == json.loads(raw)
    target.write_bytes(raw.replace(b'1499170672838272000', b'1499170672838272001', 1))
    with pytest.raises(ValueError, match='CHANGED_EVIDENCE'):
        rules.read_fields()


@pytest.mark.parametrize('key', ['blob', 'previous_blob', 'commit', 'previous_commit', 'path', 'repository',
                                 'explanation_url', 'scope', 'web_fields', 'call_fields'])
def test_binding_does_not_accept_a_different_source_or_layout(monkeypatch, key):
    fields = rules.read_fields()
    fields[key] = 'invalid'
    monkeypatch.setattr(rules, 'read_fields', lambda: fields)
    with pytest.raises(ValueError, match='^GATE_RULES_UNAVAILABLE$'):
        rules.load_report()


def test_static_report_cli_never_opens_or_echoes_an_argument(monkeypatch, capsys):
    monkeypatch.setattr(rules, 'read_fields', lambda: pytest.fail('unexpected field read'))
    assert rules.main(['untrusted.csv']) == 2
    out = capsys.readouterr()
    assert not out.out and out.err == 'GATE_RULES_NO_ARGUMENTS_EXPECTED\n'
    monkeypatch.setattr(rules, 'read_fields', lambda: (_ for _ in ()).throw(OSError('private')))
    assert rules.main([]) == 2
    out = capsys.readouterr()
    assert not out.out and out.err == 'GATE_RULES_UNAVAILABLE\n'
