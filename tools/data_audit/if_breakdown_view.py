"""Offline HTML for the internal fixed-prediction IF breakdown.

Call render(package, pair) with the existing in-memory objects. This tool has
no input path, JSON import, API endpoint, training or threshold selection.
Only the core evaluator binds, verifies and interprets the saved results.
"""
from __future__ import annotations

import base64
from datetime import date
from hashlib import sha256
import json
import math
import re

from traffic_anomaly.release_if_breakdown import (
    BREAKDOWN_BYTE_LIMIT, BREAKDOWN_PROFILE_ID, evaluate_release_if_breakdown,
)
from traffic_anomaly.release_if_evaluation import EVALUATION_BYTE_LIMIT
from traffic_anomaly.release_if_result_contract import ReleaseIFResultPackage
from traffic_anomaly.release_model_inputs import ReleaseModelInputPair

from .gate_view import _POLICIES, _controls, _ratio, _stylesheet, _table


_VIEWS = {'current13': '当前特征', 'h30_26': '当前特征与历史偏离'}
_UNDEFINED = '不可评价'
_SCOPE = {
    'version': 1,
    'profile_id': BREAKDOWN_PROFILE_ID,
    'status': 'SAVED_PREDICTION_BREAKDOWN',
    'scope': 'SAVED_RESULT_LABEL_SENSITIVITY_INTERNAL_CONSISTENCY_ONLY',
    'unit': 'minute',
    'policy_status': 'AUDIT_ONLY',
    'source_authentication': 'NOT_AUTHENTICATED',
    'model_execution': 'NOT_AUTHENTICATED',
    'time_basis': 'SOURCE_WALL_CLOCK_COMPLETION_PROXY',
    'prediction_basis': 'FIXED_SAVED_PREDICTIONS_NO_REFIT',
    'attack_categories': 'NOT_AVAILABLE_IN_SAVED_INPUTS',
}
_STYLE = """
.breakdown { display: none }
.breakdown h3 { color: var(--blue); margin: 20px 0 8px }
.breakdown .heading { color: var(--ink); margin: 2px 0 0 }
.breakdown .split { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 26px }
.breakdown tbody tr:last-child, #comparison td:nth-child(3), #comparison td:last-child { font-weight: bold }
.wrap { overflow-x: auto; max-width: 100% }
.wrap:focus-visible { outline: 2px solid var(--blue); outline-offset: 2px }
.note { overflow-wrap: anywhere }
.notes b { overflow-wrap: anywhere }
footer code { overflow-wrap: anywhere; white-space: normal }
#comparison td:nth-child(3), #comparison td:last-child { color: var(--blue) }
#comparison th:first-child { width: 15% }
@media (max-width: 1040px) {
  .breakdown .split { grid-template-columns: 1fr }
}
@media (max-width: 620px) {
  .wrap table { font-size: .78rem }
  .wrap td, .wrap th { padding: 8px 3px }
  .wrap td { white-space: normal }
  .wrap th { text-wrap: balance }
  #comparison th:first-child { width: auto }
}
@media print {
  .breakdown { display: block }
  .breakdown + .breakdown { break-before: page }
  .wrap { overflow: visible }
  .wrap h3 { break-after: avoid }
  .wrap tr { break-inside: avoid }
  .breakdown thead { display: table-header-group }
}
"""


def _number(value):
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError('INVALID_STATISTIC')
    return value


def _count(value):
    if type(value) is not int or not 0 <= value <= 10000:
        raise ValueError('INVALID_COUNT')
    return value


def _fraction(part, n):
    if _count(part) > _count(n):
        raise ValueError('INVALID_FRACTION')
    return _ratio(part, n) if n else _UNDEFINED


def _percent(rate):
    return _UNDEFINED if rate is None else f'{_number(rate):.2%}'


def _errors(row):
    counts = row['confusion_counts']
    scored = row['scored_by_kind']
    return _fraction(counts['fp'], scored['normal']), _fraction(counts['fn'], scored['attack'])


def _comparison(policies):
    rows = []
    for key in _POLICIES:
        overall = policies[key]['overall']
        fp, fn = _errors(overall)
        metrics = overall['metrics']
        rows.append((key, [fp, _percent(metrics['fpr']), fn, _percent(metrics['fnr'])]))
    return _table('comparison', '各口径下的已评分测试分钟与比例',
                  ('口径', '误报 / 正常', '误报率', '漏报 / 攻击', '漏报率'), rows)


def _coverage(key, overall):
    rows = []
    for label, field, total in (
        ('已评分', 'scored_by_kind', 'scored_test_minutes'),
        ('未评分', 'unscored_by_kind', 'excluded_unscored_test_minutes'),
        ('全部测试', 'calendar_by_kind', 'calendar_test_minutes'),
    ):
        counts = overall[field]
        rows.append((label, [_count(overall[total]), *(_count(counts[k]) for k in ('normal', 'attack', 'unknown'))]))
    return _table('coverage-' + key, key + ' 按评分状态与标签统计测试分钟',
                  ('状态', '合计', '正常候选', '攻击', '未知'), rows)


def _days(key, policy):
    errors, groups = [], []
    days = [(date.fromisoformat(d['day']).isoformat(), d) for d in policy['days']]
    for label, row in days + [('合计', policy['overall'])]:
        errors.append((label, [_count(row['excluded_unscored_test_minutes']),
                               _count(row['scored_by_kind']['unknown']), *_errors(row)]))
        normal = row['normal_groups']
        groups.append((label, [_fraction(normal[k]['fp'], normal[k]['n']) for k in ('ordinary', 'high')]))
    return (_table('daily-' + key, key + ' 逐日未评分分钟、已评分未知分钟与两类错误',
                   ('源日期', '未评分', '已评未知', '误报 / 正常', '漏报 / 攻击'), errors),
            _table('normal-' + key, key + ' 已评分正常候选中误报分钟与分母',
                   ('源日期', '普通组', '高组'), groups))


def _episodes(key, episodes):
    rows = []
    for label, group in (('全部评分', 'fully_scored'), ('部分评分', 'partly_scored')):
        item = episodes[group]
        rows.append((label, [_count(item[k]) for k in ('total', 'detected', 'no_alarm')]))
    rows.append(('全未评分', [_count(episodes['unscored']), _UNDEFINED, _UNDEFINED]))
    return _table('episodes-' + key, key + ' 攻击片段在已评分部分的报警情况',
                  ('评分范围', '片段', '有报警', '未报警'), rows)


def _block(title, table, note):
    return f"""<div class="wrap" role="region" aria-label="{title}" tabindex="0">
        <h3>{title}</h3>
        {table}
        <p class="note">{note}</p>
      </div>"""


def _policy(key, policy):
    _, meaning = _POLICIES[key]
    daily, groups = _days(key, policy)
    return f"""
    <section class="breakdown" id="{key}" aria-labelledby="title-{key}">
      <p class="heading" id="title-{key}"><b>{key}</b>　{meaning}</p>
      <div class="split">
        {_block('测试分钟覆盖', _coverage(key, policy['overall']),
                '未评分分钟单列。已评分但标签未知的分钟也不参与误报、漏报计算。')}
        {_block('攻击片段', _episodes(key, policy['episodes']),
                '只统计已评分部分的报警。部分评分且未报警，不能据此判定整段漏检。即使某分钟报警，仍保留逐分钟漏报。')}
        {_block('每日未评分、未知和错误分钟', daily,
                '源日期按完成时间代理划分。未评分包括所有标签，已评未知只含有预测的未知分钟，两列互不重叠。')}
        {_block('每天的正常候选分组', groups,
                '各格为误报分钟 / 组内已评分正常候选分钟。高组表示完成记录数较高，不能推断业务压力。')}
      </div>
    </section>"""


def _conditions(group, cal):
    if (group['feature'] != 'completed_source_record_count' or group['quantile'] != .9
            or group['method'] != 'linear' or group['comparison'] != 'STRICT_GREATER'
            or cal['quantile'] != .99 or cal['method'] != 'linear'):
        raise ValueError('UNSUPPORTED_CALIBRATION')
    lower, upper = _count(cal['lower_rank']), _count(cal['upper_rank'])
    ranks = f"第 {lower} 和 {upper} 位" if lower != upper else f"第 {lower} 位"
    return f"""
    <div class="split">
      <div class="notes">
        <p><b>分组门槛 Q90</b>　{_count(group['training_count'])} 个训练分钟的完成记录数按线性插值计算，第 90 百分位为 <b>{_number(group['threshold']):,}</b> 条。
        严格超过门槛才属于高组，等于门槛计入普通组。</p>
      </div>
      <div class="notes">
        <p><b>报警阈值 Q99</b>　保存阈值为 <b>{_number(cal['threshold']):,}</b>。
        {_count(cal['sample_count'])} 个校准分钟中，等于阈值 {_count(cal['equal_count'])} 个，严格超过 {_count(cal['strictly_above_count'])} 个。</p>
        <p>线性插值使用升序的{ranks}，上界权重 {_number(cal['upper_weight']):.0%}。只有严格超过阈值才报警。</p>
      </div>
    </div>"""


def _page(report):
    if (any(report[k] != value for k, value in _SCOPE.items())
            or report['audit_fit_policy'] not in _POLICIES or set(report['policies']) != set(_POLICIES)):
        raise ValueError('UNSUPPORTED_SCOPE')
    feature_view = report['view']
    name = _VIEWS[feature_view]
    identity, size = report['evaluation_sha256'], report['evaluation_byte_count']
    if (not re.fullmatch('[0-9a-f]{64}', identity) or type(size) is not int
            or not 0 < size <= EVALUATION_BYTE_LIMIT):
        raise ValueError('INVALID_REPORT_IDENTITY')
    policies = report['policies']
    panels = ''.join(_policy(key, policies[key]) for key in _POLICIES)
    no_test = '' if policies['P_U']['days'] else '<p class="note">没有测试分钟，所有比例均不可评价。</p>'
    css = _stylesheet() + _STYLE
    digest = base64.b64encode(sha256(css.encode()).digest()).decode('ascii')
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>隔离森林 · 保存预测的内部审计</title>
<style>{css}</style>
</head>
<body>
<main>
  <header>
    <div class="mast"><b>固定预测　/　IF</b><span>{name}　·　{feature_view}　·　原拟合口径 {report['audit_fit_policy']}</span></div>
    <div class="headline"><h1>误报与漏报审计</h1><strong class="status">BLOCKED</strong></div>
    <p>仅核查同一份已保存的固定预测。来源、标签真值及模型执行均未认证。人工演示不能代表真实结果。</p>
  </header>
  <section>
    <h2><span>01</span>同一份预测，三种标签口径</h2>
    {no_test}
    <div class="wrap" role="region" aria-label="测试分钟比较" tabindex="0">{_comparison(policies)}</div>
    <p class="note">仅统计已评分、标签可判定的测试分钟。分母为零时显示“不可评价”。比例保留两位小数，合计按分钟汇总。</p>
  </section>
  <section>
    <h2><span>02</span>检查覆盖、片段和逐日分母</h2>
    <fieldset>
      <legend>选择查看 Attempted 的处理口径</legend>
      {_controls()}
      {panels}
    </fieldset>
  </section>
  <section>
    <h2><span>03</span>分组和报警各使用哪个阈值？</h2>
    {_conditions(report['grouping'], report['calibration'])}
  </section>
  <footer>
    <b>内部一致性检查　·　正式实验 NOT_RUN</b>
    <p>视图切换只改变标签解释。页面不读取原始流量、不训练、不重新评分或选择阈值。
    保存输入没有攻击类别。日期沿用源钟面，不假设时区，片段按连续测试区间统计，跨日不必然断开。</p>
    <p>原始 v1 评价报告　·　{size} 字节　·　SHA-256 <code>{identity}</code></p>
  </footer>
</main>
</body>
</html>
"""


def render(package: ReleaseIFResultPackage, pair: ReleaseModelInputPair) -> str:
    """Render a single sealed result with its bound input pair, never loose JSON."""
    payload = evaluate_release_if_breakdown(package, pair)
    try:
        if type(payload) is not bytes or not 0 < len(payload) <= BREAKDOWN_BYTE_LIMIT:
            raise ValueError('UNSUPPORTED_PAYLOAD')
        return _page(json.loads(payload))
    except (ArithmeticError, KeyError, TypeError, ValueError, RecursionError, OSError):
        raise ValueError('IF_BREAKDOWN_VIEW_UNAVAILABLE') from None
