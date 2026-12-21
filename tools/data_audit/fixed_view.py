"""Offline human review of saved IF/AE predictions. No file or JSON inputs."""
from __future__ import annotations

import base64
from hashlib import sha256
import re

from . import fixed_minutes
from .gate_fixed import review_fixed_predictions
from .gate_view import _POLICIES, _controls, _stylesheet, _table
from .if_breakdown_view import _STYLE, _block, _count, _coverage, _errors, _number, _percent


_METHODS = {
    'if_current': ('孤立森林', '当前 13 维'),
    'ae_current': ('当前 AE', '当前 13 维'),
    'ae_h15': ('H15 AE', '15 分钟历史'),
    'ae_h30': ('H30 AE', '30 分钟历史'),
    'ae_capacity': ('容量对照 AE', '492 个参数'),
}
_STATUS = {
    'VERIFIED': '已核对', 'NOT_RUN': '未运行', 'FAILED': '失败', 'TIMEOUT': '超时',
    'RESOURCE_LIMIT': '资源超限', 'UNSUPPORTED_V1': '接口未支持',
}
_LOCAL_STYLE = """
#roster th, #roster td { text-align: left }
#roster tr:nth-child(3), #roster tr:nth-child(5) { color: var(--muted) }
#roster td:last-child { font-weight: bold }
.breakdown .split { grid-template-columns: minmax(0, 1fr) minmax(0, 1.25fr) }
.breakdown .errors tbody tr:last-child { font-weight: normal }
.breakdown .errors th { white-space: normal }
.breakdown .errors th:first-child { min-width: 4.6em }
.breakdown .errors td:nth-child(3), .breakdown .errors td:last-child { color: var(--blue) }
@media (max-width: 1100px) {
  .breakdown .split { grid-template-columns: 1fr }
}
@media (max-width: 480px) {
  #roster th, #roster td { font-size: .78rem; white-space: normal }
  .breakdown .errors th:first-child { min-width: 3.2em }
  .breakdown .errors td { font-size: .74rem }
}
@media print {
  .breakdown + .breakdown { break-before: auto }
  .breakdown { break-inside: avoid }
  .breakdown .split { grid-template-columns: 1fr }
}
"""


def _require(ok):
    if not ok:
        raise ValueError('FIXED_VIEW_UNAVAILABLE')


def _roster(report):
    methods = report['methods']
    _require(set(methods) == set(_METHODS))
    rows, supplied, missing = [], {}, []
    for key, (title, spec) in _METHODS.items():
        entry = methods[key]
        state, policies = entry['status'], entry['policies']
        _require((state == 'UNSUPPORTED_V1') == (key in ('ae_h15', 'ae_capacity')))
        if state == 'VERIFIED':
            _require(set(policies) == set(_POLICIES) and entry['result_identity'] is not None)
            supplied[title] = policies
        else:
            _require(policies is None and entry['result_identity'] is None)
            missing.append(key)
        rows.append((title, [spec, _STATUS[state]]))
    _require(missing == report['missing_methods'])
    return _table('roster', '预定的五个方法及保存结果状态', ('方法', '设计', '结果状态'), rows), supplied


def _checked_row(row, input_test):
    # The single visible coverage table must describe every displayed method.
    _require(row['scored_test_minutes'] == input_test)
    coverage = {}
    for key, total in (('calendar', 'calendar_test_minutes'), ('scored', 'scored_test_minutes'),
                       ('unscored', 'excluded_unscored_test_minutes')):
        counts = row[key + '_by_kind']
        _require(set(counts) == {'normal', 'attack', 'unknown'})
        _require(sum(_count(x) for x in counts.values()) == _count(row[total]))
        coverage[key] = counts
    _require(all(n == coverage['scored'][k] + coverage['unscored'][k]
                 for k, n in coverage['calendar'].items()))
    counts, rates = row['confusion_counts'], row['metrics']
    for subject, error, correct, name in (('normal', 'fp', 'tn', 'fpr'), ('attack', 'fn', 'tp', 'fnr')):
        n = coverage['scored'][subject]
        _require(_count(counts[error]) + _count(counts[correct]) == n)
        if n:
            _require(type(rates[name]) is float and rates[name] == counts[error] / n)
        else:
            _require(rates[name] is None and name in row['undefined_reasons'])
    return coverage


def _panel(key, supplied, input_test):
    rows = []
    first = next(iter(supplied.values()))[key]
    common = _checked_row(first, input_test)
    for title, policies in supplied.items():
        row = policies[key]
        if row is not first:
            _require(_checked_row(row, input_test) == common)
        fp, fn = _errors(row)
        rows.append((title, [fp, _percent(row['metrics']['fpr']), fn, _percent(row['metrics']['fnr'])]))
    errors = _table('errors-' + key, key + ' 已核对保存预测的逐分钟错误',
                    ('方法', '误报 / 正常', '误报率', '漏报 / 攻击', '漏报率'), rows)
    notes = []
    if first['calendar_test_minutes'] == 0:
        notes.append('没有测试分钟，误报率和漏报率均不可评价。')
    else:
        if not common['scored']['normal']:
            notes.append('无已评分的正常候选分钟，误报率不可评价。')
        if not common['scored']['attack']:
            notes.append('无已评分的攻击分钟，漏报率不可评价。')
    hint = ''.join(notes) or '误报率以已评分的正常候选为分母，漏报率以已评分的攻击分钟为分母。分母为零时显示“不可评价”。'
    return f"""
    <section class="breakdown" id="{key}" aria-labelledby="title-{key}">
      <p class="heading" id="title-{key}"><b>{key}</b>　{_POLICIES[key][1]}</p>
      <div class="split">
        {_block('测试分钟覆盖', _coverage(key, first),
                '未评分的攻击分钟单列，不计作漏报。已评分但标签未知的分钟也不参与两项比例计算。')}
        <div class="errors">
          {_block('已核对的保存预测', errors, hint)}
        </div>
      </div>
    </section>"""


def _results(supplied, input_test):
    if not supplied:
        return '<p>无可核对的分数，误报率和漏报率均不可评价。</p>'
    panels = ''.join(_panel(key, supplied, input_test) for key in _POLICIES)
    return f"""
    <fieldset>
      <legend>切换 Attempted 记录的处理口径</legend>
      {_controls()}
      {panels}
    </fieldset>
    <p class="note">切换口径只改变标签解释。每种方法都沿用自己的保存预测，分数严格超过各自的 Q99 阈值才报警。逐分钟计数，未对整个攻击片段补记报警。</p>"""


_DEMO_METHODS = ('if_current', 'ae_current', 'ae_h30')
_LABELS = {'normal': '正常候选', 'attack': '攻击', 'unknown': '未知'}
_OUTCOMES = {'tp': '命中', 'tn': '正确未报', 'fp': '误报', 'fn': '漏报', 'unknown': '不计'}
_WALK_STYLE = """
#walkthrough .split { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 22px }
#walkthrough h3 { font-size: .9rem; margin: 0 0 10px }
#walkthrough tbody tr:last-child { background: transparent; font-weight: normal }
#walkthrough td, #walkthrough th { white-space: normal; overflow-wrap: anywhere }
#walkthrough td:last-child, #walkthrough .note b { color: var(--blue) }
@media (max-width: 900px) {
  #walkthrough .split { grid-template-columns: 1fr }
}
@media (max-width: 480px) {
  #walkthrough td, #walkthrough th { font-size: .75rem; padding: 7px 2px }
}
@media print {
  #walkthrough { break-inside: auto }
  #walkthrough details { break-inside: avoid }
  #walkthrough h2 { break-after: avoid }
  #walkthrough .split { grid-template-columns: 1fr 1fr }
}
"""


def _display_score(value):
    # Preserve distinct binary64 values immediately around Q99.
    _require(type(value) is float)
    return repr(_number(value)).removesuffix('.0')


def _minute(row, *, shared):
    i, labels, methods = row['index'], row['labels'], row['methods']
    _require(set(methods) == set(_DEMO_METHODS) and set(labels) == set(_POLICIES))
    names = [_METHODS[key][0] for key in _DEMO_METHODS]
    headers = ['方法', '分数与 Q99', '保存结果']
    scores = []
    if shared:
        _require(set(labels.values()) == {'attack'})
        headers.append('三种口径')
    for key, name in zip(_DEMO_METHODS, names, strict=True):
        method = methods[key]
        result = method['prediction']
        score, threshold = method['score'], method['threshold']
        _require(type(result) is bool and set(method['outcomes']) == set(_POLICIES))
        left, right = _display_score(score), _display_score(threshold)
        sign = '=' if score == threshold else '>' if score > threshold else '<'
        values = [f'{left} {sign} {right}', '报警' if result else '未报警']
        if shared:
            _require(len(set(method['outcomes'].values())) == 1)
            values.append(_OUTCOMES[method['outcomes']['P_U']])
        scores.append((name, values))
    table = _table(f'minute-score-{i}', f'下标 {i} 的保存分数、阈值与报警', headers, scores)
    h30 = methods['ae_h30']
    current, history, total = (_display_score(h30[k]) for k in ('current_mse', 'history_mse', 'score'))
    if shared:
        title = '分数等于阈值，算报警吗？'
        explanation = """<div class="notes"><h3>严格超过阈值才报警</h3>
          <p>这是首个已评分的测试分钟，三种口径都记为攻击。孤立森林和 H30 AE 的分数恰好等于各自的阈值，都没有报警，因此计为漏报。</p>
          <p>此前处于预热期的测试分钟没有分数，不能当作未报警。</p></div>"""
    else:
        title = '同一次报警，为什么有三种评价？'
        rows = [(f'{policy} · {_LABELS[labels[policy]]}',
                 [_OUTCOMES[methods[k]['outcomes'][policy]] for k in _DEMO_METHODS]) for policy in _POLICIES]
        verdicts = _table(f'minute-label-{i}', f'下标 {i} 的同一组预测按三种口径评价', ['口径与标签', *names], rows)
        explanation = f"""<div><h3>保持预测不变，只换标签口径</h3>{verdicts}
          <p class="note">这是首个三种口径给出不同标签的已评分测试分钟。P_U 下标签未知，不计入误报率和漏报率的分母。</p></div>"""
    return f"""<details open>
      <summary>下标 {i}　{title}</summary>
      <div class="split">
        <div><h3>对照各自的阈值</h3>{table}
          <p class="note"><b>H30 AE</b>　（{current} + {history}）÷ 2 = {total}。
            两项依次是该方法的当前特征和历史偏离的重构均方误差。</p></div>
        {explanation}
      </div>
    </details>"""


def _walkthrough(minutes, input_test):
    _require(type(minutes) is list)
    if not minutes:
        return ''
    # The projection admits a single sealed fixture. Choose by input order
    # and label disagreement, never by a model's score or performance.
    indices = [_count(row['index']) for row in minutes]
    _require(len(minutes) == input_test == 16 and indices == sorted(set(indices)))
    differing = next((r for r in minutes if len(set(r['labels'].values())) == 3), None)
    _require(indices[0] == 137 and differing is not None and differing['index'] == 143)
    return f"""
  <section id="walkthrough">
    <h2><span>03</span>同一分钟，三种方法各自报不报警？</h2>
    <p>本例采用人为给定的分数和预测。下标从 0 开始，按整个样例编号。这里并列三种口径，不随上方切换。</p>
    {_minute(minutes[0], shared=True)}
    {_minute(differing, shared=False)}
    <p class="note">当前 AE 用自身的重构均方误差打分，H30 AE 使用自己的两组误差。两个模型的当前误差不能互换，
      逐特征误差未保存。分数不宜跨方法比较，不能把差异归因于历史，也不能据此推断真实检测效果。</p>
  </section>"""


def _page(report, minutes):
    _require(report['schema'] == 'G13U_FIXED_REVIEW_V1' and report['scope'] == 'FIXED_PACKAGE_REVIEW_ONLY'
             and report['gate'] == 'BLOCKED' and report['execution_permitted'] is False
             and report['status'] == 'INCOMPLETE_ROSTER' and report['model_common_valid_minutes'] is None
             and report['model_execution'] == report['source_authentication'] == 'NOT_AUTHENTICATED'
             and report['state_basis'] == 'CALLER_DECLARED_WHEN_NO_PACKAGE')
    for name in ('design_sha256', 'common_mask_sha256'):
        _require(re.fullmatch('[0-9a-f]{64}', report[name]))
    training = _count(report['training_count'])
    calibration = _count(report['calibration_count'])
    available, test = _count(report['input_common_minutes']), _count(report['input_test_minutes'])
    minimum = _count(report['if_template_minimum'])
    _require(training + calibration + test <= available and minimum == 32
             and report['if_template_met'] is (training >= minimum))
    note = (f'训练分钟数达到孤立森林草案的 {minimum} 个样本下限，仅满足这一项数量要求。'
            if report['if_template_met'] else
            f'训练分钟数不足孤立森林草案要求的 {minimum} 个样本，需重审试点设置。')
    roster, supplied = _roster(report)
    walkthrough = _walkthrough(minutes, test)
    css = _stylesheet() + _STYLE + _LOCAL_STYLE + (_WALK_STYLE if walkthrough else '')
    digest = base64.b64encode(sha256(css.encode()).digest()).decode('ascii')
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>人工输入演示 · 固定预测核对 · 五组未齐</title>
<style>{css}</style>
</head>
<body>
<main>
  <header>
    <div class="mast"><b>人工输入演示　/　仅供人工复核</b><span>IF 与自编码器（AE）</span></div>
    <div class="headline"><h1>固定预测核对 · 五组未齐</h1><strong class="status">BLOCKED</strong></div>
    <p>输入来源与模型执行未认证。五组中有 <b>{len(supplied)} 组</b>保存结果通过一致性核对，模型共同有效分钟尚未确定。不能据此判断哪种方法更好。</p>
  </header>
  <section>
    <h2><span>01</span>哪些结果可以核对？</h2>
    <div class="split">
      {roster}
      <aside>
        <h3>输入资格与模型结果分开记录</h3>
        <p>全部时段共有 <b>{available:,} 分钟</b>满足输入要求，其中测试段有 <b>{test:,} 分钟</b>。这些计数不能代替模型评分覆盖。</p>
        <p>另核得 {training:,} 个训练分钟和 {calibration:,} 个校准分钟。{note}</p>
      </aside>
    </div>
    <p class="note">“已核对”仅说明结果包与输入一致。未运行、失败、超时或资源超限均为提交方声明。当前接口不支持 H15 和容量对照，缺失结果不补零。</p>
  </section>
  <section>
    <h2><span>02</span>同一批测试分钟中，有多少误报和漏报？</h2>
    {_results(supplied, test)}
  </section>{walkthrough}
  <footer>
    <b>仅核对固定预测　·　INCOMPLETE_ROSTER　·　正式实验 NOT_RUN</b>
    <p>页面不训练、不重新评分或选择阈值。以下摘要用于核对试点草案与输入分钟范围。</p>
    <p>试点草案 SHA-256　<code>{report['design_sha256']}</code></p>
    <p>输入共同有效掩码 SHA-256　<code>{report['common_mask_sha256']}</code></p>
  </footer>
</main>
</body>
</html>
"""


def render(raw, prepared, slots, *, require_demo=False) -> str:
    """Bind inputs via the review entry point. Never accept a standalone report."""
    report = review_fixed_predictions(raw, prepared, slots)
    try:
        minutes = fixed_minutes.project(raw, prepared, slots, report)
    except ValueError:
        raise ValueError('FIXED_VIEW_UNAVAILABLE') from None
    if require_demo and not minutes:
        raise ValueError('DEMO_CASE_REQUIRED')
    try:
        return _page(report, minutes)
    except (ArithmeticError, KeyError, TypeError, ValueError, AttributeError, RecursionError, OSError):
        raise ValueError('FIXED_VIEW_UNAVAILABLE') from None
