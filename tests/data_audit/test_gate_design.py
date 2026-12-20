"""Check a proposal against available engineering definitions without any model."""
import hashlib
import json
from pathlib import Path

import pytest

from tools.data_audit import gate_design as design


def test_snapshot_matches_published_proposal(monkeypatch):
    def no_execution(*args, **kwargs):
        pytest.fail('detector execution or preprocessing is not part of design review')

    for owner, attr in [(design.forest, 'fit_release_iforest'), (design.prep, 'prepare_release_inputs'),
                        (design.ae, '_build_network')]:
        monkeypatch.setattr(owner, attr, no_execution)
    actual = design.review()
    document = Path('docs/research/2026-12-21-pilot-design.json').read_bytes()
    assert actual == json.loads(document)
    assert actual['gate'] == 'BLOCKED' and actual['execution_permitted'] is False
    assert actual['status'] == 'PROPOSED_NOT_FROZEN'
    assert actual['operations'] and set(actual['operations'].values()) == {'NOT_RUN'}
    assert actual['model_common_valid_minutes'] is None
    assert actual['profile_sha256'] == 'c1d3714917aebac45a7dac1df164e667b71f95b95d713786d040c42cb5645f87'
    digest = actual.pop('design_sha256')
    assert digest == hashlib.sha256(json.dumps(actual, sort_keys=True, allow_nan=False,
        separators=(',', ':')).encode('utf8')).hexdigest()
    assert actual['preparation']['policy_status'] == 'AUDIT_ONLY'
    assert actual['preparation']['windows'] == [15, 30]
    assert len(actual['preparation']['feature_names']) == 13
    assert actual['preparation']['epsilon'] == 1e-6
    assert set(actual['decisions']) == {f'D{i}' for i in range(1, 7)}
    assert actual['decisions']['D5'] == actual['decisions']['D6'] == 'NOT_APPROVED'


def test_all_contrasts_are_retained_with_explicit_gaps():
    model = design.review()['models']
    assert list(model) == ['if_current', 'ae_current', 'ae_h15', 'ae_h30', 'ae_capacity']
    assert [s['release_view'] for s in model.values()] == ['current13', 'current13', None, 'h30_26', None]
    assert [s['configuration']['parameter_count'] for k, s in model.items() if k.startswith('ae')] == [
        288, 509, 509, 492]
    assert model['ae_h15']['configuration']['history_window'] == 15
    assert model['ae_capacity']['configuration']['architecture'] == [13, 14, 3, 14, 13]
    assert model['if_current']['configuration'] == dict(input_width=13, n_estimators=16,
        max_samples=32, max_features=1.0, bootstrap=False, contamination='auto', random_state=42, n_jobs=1)


@pytest.mark.parametrize('key,value', [
    ('gate', 'PASSED'), ('execution_permitted', 0), ('execution_permitted', True),
    ('profile_sha256', 'f'*64), ('operations', {'real_training':'NOT_RUN'}),
    ('model_common_valid_minutes', 1831), ('source_rows', 0),
])
def test_changed_evidence_cannot_enter_receipt(monkeypatch, key, value):
    report = design.gate_profile.report()
    report[key] = value
    monkeypatch.setattr(design.gate_profile, 'report', lambda: report)
    with pytest.raises(ValueError):
        design.review()


@pytest.mark.parametrize('key,value', [
    ('parameter_count', 493), ('epochs', False), ('random_state', 43),
    ('architecture', [13, 8, 3, 8, 13]), ('history_window', 30),
])
def test_legacy_profile_drift_requires_review(monkeypatch, key, value):
    resolver = design.profiles.resolve_candidate_ae_configuration

    def changed(method, history_window=None, **kwargs):
        out = resolver(method, history_window, **kwargs)
        if history_window == 15:
            out[key] = value
        return out

    monkeypatch.setattr(design.profiles, 'resolve_candidate_ae_configuration', changed)
    with pytest.raises(ValueError):
        design.review()


def test_changed_forest_template_requires_explicit_version(monkeypatch, capsys):
    import dataclasses
    original = design.forest._configuration

    def drift(width, n):
        return dataclasses.replace(original(width, n), random_state=13)

    monkeypatch.setattr(design.forest, '_configuration', drift)
    assert design.main([]) == 2
    assert not capsys.readouterr().out


def test_review_rejects_changes_before_printing(monkeypatch, capsys):
    assert design.main(['--execute']) == 2
    assert not capsys.readouterr().out

    def fail():
        raise ValueError('private/path')

    monkeypatch.setattr(design, 'review', fail)
    assert design.main([]) == 2
    out = capsys.readouterr()
    assert not out.out and 'private' not in out.err and 'BLOCKED' in out.err
