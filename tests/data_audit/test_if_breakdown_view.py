"""Only in-memory, artificial, hand-scored cases. No serving or CSV access."""
import base64
from hashlib import sha256
import json
from unittest.mock import patch

import pytest

from tests.core.release_if_evaluation_cases import sealed_evaluation_case
from tests.data_audit.test_gate_view import AuditHTML
from tools.data_audit import if_breakdown_view as view
from traffic_anomaly.release_if_evaluation import (
    EVALUATION_BYTE_LIMIT, ReleaseIFEvaluationError, evaluate_release_if_result,
)


@pytest.fixture(scope='module')
def mixed():
    return sealed_evaluation_case()


def test_uses_bound_evaluator_once_only_without_revealing_values(mixed):
    with patch.object(view, 'evaluate_release_if_breakdown', wraps=view.evaluate_release_if_breakdown) as evaluate:
        markup = view.render(mixed.package, mixed.pair)
        evaluate.assert_called_once_with(mixed.package, mixed.pair)
    assert markup == view.render(mixed.package, mixed.pair)
    page = AuditHTML(markup)
    assert page.unsafe == []
    assert len(page.ids) == len(set(page.ids))
    assert [a['id'] for a in page.inputs] == page.labels
    assert [a['aria-controls'] for a in page.inputs] == ['P_U', 'P_B', 'P_A']
    css = markup.split('<style>')[1].split('</style>')[0]
    digest = base64.b64encode(sha256(css.encode()).digest()).decode()
    assert f"style-src 'sha256-{digest}'" in markup and "default-src 'none'" in markup
    for label in ('BLOCKED', 'NOT_RUN', '人工', '未认证', '固定预测', 'current13', '原拟合口径 P_U'):
        assert label in markup
    for term in ('http:', 'https:', 'url(', '@import', 'file:', 'javascript:', 'raw_values', 'test_indices',
                 'lower_score', 'upper_score', 'artificial-', 'source_schema_id', 'manifest_byte_count',
                 mixed.pair.configuration_sha256, mixed.package.identity.manifest_sha256):
        assert term not in markup


def test_three_policies_on_the_same_scored_axis(mixed):
    tables = AuditHTML(view.render(mixed.package, mixed.pair)).tables
    assert tables['comparison'][1:] == [
        ['P_U', '1 / 12', '8.33%', '1 / 2', '50.00%'],
        ['P_B', '2 / 14', '14.29%', '1 / 2', '50.00%'],
        ['P_A', '1 / 12', '8.33%', '2 / 4', '50.00%'],
    ]
    assert tables['coverage-P_U'][1:] == [
        ['已评分', '18', '12', '2', '4'],
        ['未评分', '30', '27', '1', '2'],
        ['全部测试', '48', '39', '3', '6'],
    ]
    assert tables['coverage-P_A'][1:] == [
        ['已评分', '18', '12', '4', '2'],
        ['未评分', '30', '27', '2', '1'],
        ['全部测试', '48', '39', '6', '3'],
    ]
    for name, unknown, fp, fn in [('P_U', 4, '1 / 12', '1 / 2'),
                                  ('P_B', 2, '2 / 14', '1 / 2'),
                                  ('P_A', 2, '1 / 12', '2 / 4')]:
        assert tables['daily-' + name][1:] == [
            ['2026-01-01', '30', str(unknown), fp, fn],
            ['合计', '30', str(unknown), fp, fn],
        ]
        assert tables['normal-' + name][1:] == [
            ['2026-01-01', fp, '不可评价'],
            ['合计', fp, '不可评价'],
        ]


def test_episodes_separate_never_scored_and_no_alarm(mixed):
    markup = view.render(mixed.package, mixed.pair)
    tables = AuditHTML(markup).tables
    assert tables['episodes-P_U'][1:] == [
        ['全部评分', '1', '1', '0'],
        ['部分评分', '0', '0', '0'],
        ['全未评分', '1', '不可评价', '不可评价'],
    ]
    assert tables['episodes-P_A'][1:] == [
        ['全部评分', '2', '2', '0'],
        ['部分评分', '0', '0', '0'],
        ['全未评分', '1', '不可评价', '不可评价'],
    ]
    assert '不能据此判定整段漏检' in markup
    assert '保留逐分钟漏报' in markup


@pytest.mark.parametrize(('scenario', 'expected'), [
    ('no_test', ['不可评价'] * 4),
    ('all_unknown', ['不可评价'] * 4),
    ('no_attack', ['4 / 18', '22.22%', '不可评价', '不可评价']),
    ('no_normal', ['不可评价', '不可评价', '14 / 18', '77.78%']),
    ('no_positive', ['0 / 12', '0.00%', '2 / 2', '100.00%']),
])
def test_missing_denominator_is_not_zero(scenario, expected):
    case = sealed_evaluation_case(scenario=scenario, view='h30_26')
    markup = view.render(case.package, case.pair)
    tables = AuditHTML(markup).tables
    assert tables['comparison'][1] == ['P_U', *expected]
    assert 'h30_26' in markup and '分母为零' in markup
    if scenario == 'no_test':
        assert len(tables['daily-P_U']) == 2
        assert '没有测试分钟' in markup
    if scenario == 'all_unknown':
        assert tables['coverage-P_U'][1] == ['已评分', '18', '0', '0', '18']
    if scenario == 'no_positive':
        assert tables['episodes-P_U'][1] == ['全部评分', '1', '0', '1']
    if scenario == 'no_normal':
        assert tables['episodes-P_U'][2] == ['部分评分', '1', '1', '0']


def test_calibration_and_grouping_remain_separate(mixed):
    markup = view.render(mixed.package, mixed.pair)
    assert 'Q90' in markup and 'Q99' in markup
    for expression in ('18 个训练分钟', '10 个校准分钟', '第 9 和 10 位', '91%', '等于阈值 10', '严格超过 0'):
        assert expression in markup


def test_footer_links_to_the_original_evaluation_not_the_projection(mixed):
    original = evaluate_release_if_result(mixed.package, mixed.pair)
    markup = view.render(mixed.package, mixed.pair)
    footer = markup.split('<footer>')[1].split('</footer>')[0]
    assert f'<code>{sha256(original).hexdigest()}</code>' in footer
    assert f'{len(original)} 字节' in footer
    assert '人工演示' in markup and '真实结果' in markup


def test_malformed_evaluation_identity_cannot_enter_footer(mixed):
    original = view.evaluate_release_if_breakdown(mixed.package, mixed.pair)
    for key, value in [('evaluation_sha256', 'a' * 63), ('evaluation_sha256', 'B' * 64),
                       ('evaluation_sha256', '0' * 64 + '\n'), ('evaluation_sha256', 'z' * 64),
                       ('evaluation_sha256', '<private>'), ('evaluation_byte_count', -1),
                       ('evaluation_byte_count', 0), ('evaluation_byte_count', False),
                       ('evaluation_byte_count', EVALUATION_BYTE_LIMIT + 1)]:
        report = json.loads(original)
        report[key] = value
        with patch.object(view, 'evaluate_release_if_breakdown', return_value=json.dumps(report).encode()):
            with pytest.raises(ValueError, match='^IF_BREAKDOWN_VIEW_UNAVAILABLE$'):
                view.render(mixed.package, mixed.pair)


def test_raw_json_or_a_mismatched_package_cannot_replace_the_evaluator(mixed):
    other = sealed_evaluation_case(scenario='all_unknown')
    for package, pair in ((b'{"private":true}', mixed.pair), (mixed.package, {}),
                          (mixed.package, other.pair)):
        with pytest.raises(ReleaseIFEvaluationError) as exc:
            view.render(package, pair)
        assert 'private' not in str(exc.value)


def test_wrong_projection_cannot_inject_text_or_upgrade_the_scope(mixed):
    original = view.evaluate_release_if_breakdown(mixed.package, mixed.pair)
    for field, value in [('status', 'PASS'), ('source_authentication', 'AUTHENTICATED'),
                         ('model_execution', 'AUTHENTICATED'), ('view', '<script>private</script>'),
                         ('audit_fit_policy', 'private'), ('policy_status', 'ADOPTED'),
                         ('prediction_basis', 'TRAINED')]:
        report = json.loads(original)
        report[field] = value
        with patch.object(view, 'evaluate_release_if_breakdown', return_value=json.dumps(report).encode()):
            with pytest.raises(ValueError) as exc:
                view.render(mixed.package, mixed.pair)
        assert 'private' not in str(exc.value)


def test_incompatible_render_values_are_not_echoed(mixed):
    original = view.evaluate_release_if_breakdown(mixed.package, mixed.pair)
    for path in (('grouping', 'training_count'), ('calibration', 'sample_count'),
                 ('calibration', 'lower_rank'), ('calibration', 'equal_count'),
                 ('policies', 'P_U', 'episodes', 'fully_scored', 'total'),
                 ('policies', 'P_A', 'overall', 'scored_by_kind', 'unknown'),
                 ('policies', 'P_B', 'overall', 'normal_groups', 'ordinary', 'n')):
        report = json.loads(original)
        node = report
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = '<private>'
        with patch.object(view, 'evaluate_release_if_breakdown', return_value=json.dumps(report).encode()):
            with pytest.raises(ValueError, match='^IF_BREAKDOWN_VIEW_UNAVAILABLE$'):
                view.render(mixed.package, mixed.pair)


def test_payload_and_missing_style_failure_never_leak_paths(mixed):
    with patch.object(view, '_stylesheet', side_effect=OSError('private-example')):
        with pytest.raises(ValueError, match='^IF_BREAKDOWN_VIEW_UNAVAILABLE$'):
            view.render(mixed.package, mixed.pair)
    for payload in (b'', b'{invalid', b'{}', b'0' * (view.BREAKDOWN_BYTE_LIMIT + 1)):
        with patch.object(view, 'evaluate_release_if_breakdown', return_value=payload):
            with pytest.raises(ValueError, match='^IF_BREAKDOWN_VIEW_UNAVAILABLE$'):
                view.render(mixed.package, mixed.pair)
