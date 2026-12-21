"""Offline review of invented saved IF and AE outputs. No model or HTTP server."""
import base64
from copy import deepcopy
from hashlib import sha256
from unittest.mock import patch

import pytest

from tests.core.release_if_evaluation_cases import sealed_evaluation_case
from tests.data_audit.fixed_cases import fixed_case
from tests.data_audit.test_gate_view import AuditHTML
from tools.data_audit import fixed_view as view


@pytest.fixture(scope='module')
def example():
    return fixed_case()


def _args(c):
    return c.raw, c.prepared, {'if_current': c.package, 'ae_current': c.current, 'ae_h30': c.h30}


@pytest.fixture(scope='module')
def html(example):
    with patch.object(view, 'review_fixed_predictions', wraps=view.review_fixed_predictions) as review:
        result = view.render(*_args(example))
        review.assert_called_once_with(*_args(example))
    return result


def test_explicit_scope_fixed_roster_and_no_external_requests(example, html):
    assert html == view.render(*_args(example))
    page = AuditHTML(html)
    assert not page.unsafe and len(set(page.ids)) == len(page.ids)
    assert page.labels == [item['id'] for item in page.inputs]
    assert [i['aria-controls'] for i in page.inputs] == ['P_U', 'P_B', 'P_A']
    assert [r[0] for r in page.tables['roster'][1:]] == [
        '孤立森林', '当前 AE', 'H15 AE', 'H30 AE', '容量对照 AE']
    assert [r[2] for r in page.tables['roster'][1:]] == [
        '已核对', '已核对', '接口未支持', '已核对', '接口未支持']
    for term in ('人工输入', '五组未齐', 'BLOCKED', 'INCOMPLETE_ROSTER', '输入来源与模型执行未认证',
                 '仅供人工复核', '模型共同有效分钟尚未确定', '6 个训练分钟', '32', '需重审',
                 '33 分钟', '16 分钟', '5 个校准分钟', '不可评价', '严格超过'):
        assert term in html
    for hidden in ('http:', 'https:', 'javascript:', 'url(', '@import', 'file:', 'invented-', 'training_losses',
                   'raw_values', 'manifest_byte_count', '最佳', '排名', example.raw.identity.manifest_sha256):
        assert hidden not in html
    style = html.split('<style>')[1].split('</style>')[0]
    digest = base64.b64encode(sha256(style.encode()).digest()).decode('ascii')
    assert "default-src 'none'" in html and f"style-src 'sha256-{digest}'" in html
    report = view.review_fixed_predictions(*_args(example))
    for key in ('design_sha256', 'common_mask_sha256'):
        assert f"<code>{report[key]}</code>" in html


def test_fixed_walkthrough_shows_the_same_minutes_without_reclassifying(html):
    page = AuditHTML(html)
    assert '<h2><span>03</span>' in html and html.count('<details open>') == 2
    assert html.index('</fieldset>') < html.index('id="walkthrough"') < html.index('<footer>')
    assert page.tables['minute-score-137'][1:] == [
        ['孤立森林', '5.92 = 5.92', '未报警', '漏报'],
        ['当前 AE', '5 > 4', '报警', '命中'],
        ['H30 AE', '8 = 8', '未报警', '漏报'],
    ]
    assert page.tables['minute-score-143'][1:] == [
        ['孤立森林', '7 > 5.92', '报警'],
        ['当前 AE', '4 = 4', '未报警'],
        ['H30 AE', '10 > 8', '报警'],
    ]
    assert page.tables['minute-label-143'] == [
        ['口径与标签', '孤立森林', '当前 AE', 'H30 AE'],
        ['P_U · 未知', '不计', '不计', '不计'],
        ['P_B · 正常候选', '误报', '正确未报', '误报'],
        ['P_A · 攻击', '命中', '漏报', '命中'],
    ]
    for term in ('人为给定', '下标从 0 开始', '首个已评分的测试分钟', '等于阈值', '不随上方切换',
                 '（7.5 + 8.5）÷ 2 = 8', '（9.5 + 10.5）÷ 2 = 10', '重构均方误差',
                 '不能把差异归因于历史', '逐特征误差', '未保存'):
        assert term in html
    assert 'minute-score-107' not in html and 'minute-score-184' not in html
    assert '2026-01-' not in html and 'raw_values' not in html


def test_walkthrough_uses_one_reviewed_projection_and_rejects_bad_display_fields(example):
    from tools.data_audit import fixed_minutes
    args = _args(example)
    report = view.review_fixed_predictions(*args)
    minutes = fixed_minutes.project(*args, report)
    with patch.object(view, 'review_fixed_predictions', return_value=report), \
            patch.object(fixed_minutes, 'project', return_value=[]) as project:
        standalone = view.render(*args)
        project.assert_called_once_with(*args, report)
        assert 'id="walkthrough"' not in standalone and 'minute-score-' not in standalone
    for path, value in (
        ((0, 'index'), True), ((6, 'index'), 137),
        ((0, 'labels', 'P_U'), '<script>private</script>'),
        ((0, 'methods', 'if_current', 'score'), float('nan')),
        ((0, 'methods', 'ae_current', 'prediction'), 1),
        ((6, 'methods', 'ae_h30', 'history_mse'), 'private'),
        ((6, 'methods', 'ae_h30', 'outcomes', 'P_A'), 'private'),
    ):
        changed = deepcopy(minutes)
        target = changed
        for step in path[:-1]:
            target = target[step]
        target[path[-1]] = value
        with patch.object(view, 'review_fixed_predictions', return_value=report), \
                patch.object(fixed_minutes, 'project', return_value=changed):
            with pytest.raises(ValueError, match='^FIXED_VIEW_UNAVAILABLE$'):
                view.render(*args)


def test_minute_scores_keep_adjacent_threshold_values_distinct():
    assert view._display_score(3.9999999999999996) == '3.9999999999999996'
    assert view._display_score(4.) == '4'
    assert view._display_score(4.000000000000001) == '4.000000000000001'


def test_minute_counts_and_denominators_by_policy(html):
    tables = AuditHTML(html).tables
    assert tables['coverage-P_U'][1:] == [
        ['已评分', '16', '6', '7', '3'],
        ['未评分', '62', '57', '5', '0'],
        ['全部测试', '78', '63', '12', '3'],
    ]
    assert tables['errors-P_U'][1:] == [
        ['孤立森林', '2 / 6', '33.33%', '5 / 7', '71.43%'],
        ['当前 AE', '3 / 6', '50.00%', '3 / 7', '42.86%'],
        ['H30 AE', '2 / 6', '33.33%', '3 / 7', '42.86%'],
    ]
    assert tables['errors-P_B'][1:] == [
        ['孤立森林', '4 / 8', '50.00%', '6 / 8', '75.00%'],
        ['当前 AE', '3 / 8', '37.50%', '3 / 8', '37.50%'],
        ['H30 AE', '4 / 8', '50.00%', '4 / 8', '50.00%'],
    ]
    assert tables['errors-P_A'][1:] == [
        ['孤立森林', '2 / 6', '33.33%', '6 / 10', '60.00%'],
        ['当前 AE', '3 / 6', '50.00%', '5 / 10', '50.00%'],
        ['H30 AE', '2 / 6', '33.33%', '4 / 10', '40.00%'],
    ]


def test_missing_results_do_not_turn_into_zero_predictions(example):
    raw, prepared, slots = _args(example)
    markup = view.render(raw, prepared, dict(slots, if_current='TIMEOUT', ae_current='FAILED'))
    assert 'id="walkthrough"' not in markup
    assert '超时' in markup and '失败' in markup
    page = AuditHTML(markup)
    assert page.tables['errors-P_U'][1:] == [['H30 AE', '2 / 6', '33.33%', '3 / 7', '42.86%']]
    empty = view.render(raw, prepared, dict(if_current='NOT_RUN', ae_current='TIMEOUT', ae_h30='RESOURCE_LIMIT'))
    assert set(AuditHTML(empty).tables) == {'roster'}
    for term in ('未运行', '超时', '资源超限', '无可核对的分数', '不可评价'):
        assert term in empty
    assert '0.00%' not in empty


@pytest.mark.parametrize('scenario,values', [
    ('no_test', ['不可评价'] * 4),
    ('all_unknown', ['不可评价'] * 4),
    ('no_normal', ['不可评价', '不可评价', '14 / 18', '77.78%']),
    ('no_attack', ['4 / 18', '22.22%', '不可评价', '不可评价']),
    ('no_positive', ['0 / 12', '0.00%', '2 / 2', '100.00%']),
])
def test_zero_denominators_stay_distinct_from_zero_errors(scenario, values):
    case = sealed_evaluation_case(scenario=scenario)
    slots = dict(if_current=case.package, ae_current='NOT_RUN', ae_h30='NOT_RUN')
    markup = view.render(case.raw, case.prepared, slots)
    page = AuditHTML(markup)
    assert page.tables['errors-P_U'][1:] == [['孤立森林', *values]]
    if scenario == 'no_test':
        assert '没有测试分钟' in markup
    if scenario in ('all_unknown', 'no_normal'):
        assert '无已评分的正常候选分钟' in markup
    if scenario in ('all_unknown', 'no_attack'):
        assert '无已评分的攻击分钟' in markup
    if scenario == 'no_positive':
        assert '无已评分的' not in markup


def test_no_slot_or_input_substitution(example):
    raw, prepared, slots = _args(example)
    for invalid in ({}, dict(slots, ae_h15='NOT_RUN'), dict(slots, ae_current=example.h30),
                    dict(slots, if_current='<script>private</script>')):
        with pytest.raises(ValueError) as error:
            view.render(raw, prepared, invalid)
        assert 'private' not in str(error.value)
    with pytest.raises(ValueError):
        view.render(sealed_evaluation_case().raw, prepared, slots)


def test_contradictory_or_unsafe_reports_never_render(example):
    report = view.review_fixed_predictions(*_args(example))
    for path, value in (
        (('status',), 'COMPLETE'), (('scope',), 'EXECUTION_VERIFIED'), (('gate',), 'PASS'),
        (('model_common_valid_minutes',), 0), (('model_execution',), 'CERTIFIED'),
        (('input_common_minutes',), True), (('if_template_met',), True),
        (('if_template_minimum',), 6), (('training_count',), 20),
        (('execution_permitted',), True), (('source_authentication',), 'AUTHENTICATED'),
        (('common_mask_sha256',), '<script>private</script>'), (('design_sha256',), 'f' * 63),
        (('methods', 'ae_h15', 'status'), 'NOT_RUN'),
        (('methods', 'if_current', 'status'), 'FAILED'),
        (('methods', 'ae_h30', 'policies', 'P_U', 'scored_by_kind', 'normal'), 7),
        (('methods', 'ae_current', 'policies', 'P_A', 'metrics', 'fnr'), 0.0),
        (('methods', 'ae_current', 'policies', 'P_U', 'metrics', 'fpr'), float('nan')),
    ):
        changed = deepcopy(report)
        target = changed
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        with patch.object(view, 'review_fixed_predictions', return_value=changed):
            with pytest.raises(ValueError, match='^FIXED_VIEW_UNAVAILABLE$'):
                view.render(*_args(example))
