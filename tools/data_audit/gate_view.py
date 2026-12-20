"""Make one standalone HTML file from the pinned G13U aggregate, offline.

Usage: python -m tools.data_audit.gate_view --output NEW.html
Use a new filename in an existing, trusted local directory. No dataset,
report path, executable template or model input is accepted.
"""
from __future__ import annotations

import base64
from datetime import date
from hashlib import sha256
from html import escape
import os
from pathlib import Path
import stat
import sys

if __package__:
    from .gate_supply import load_supply
else:
    from gate_supply import load_supply


_STAGES = {'train': '训练', 'validation': '验证', 'calibration': '校准', 'test': '测试'}
_POLICIES = {
    'P_U': ('未知', '含 Attempted 的分钟全部记为未知，即使同一分钟有明确攻击。'),
    'P_B': ('正常', 'Attempted 记录按正常计。同一分钟若有明确攻击，仍记为攻击。'),
    'P_A': ('攻击', 'Attempted 记录按攻击计。这里的攻击包括相关尝试，不能推断攻击成功。'),
}
_KEYS = ('normal', 'attack', 'unknown')


def _cells(items, tag='td'):
    attrs = ' scope="col"' if tag == 'th' else ''
    labels = (f'{v:,}' if type(v) is int else escape(v) for v in items)
    return ''.join(f'<{tag}{attrs}>{label}</{tag}>' for label in labels)


def _table(name, caption, headers, rows, *, composition=False):
    body = []
    for title, values in rows:
        first = _cells(values[:1])
        chart = f'<td class="plot">{_stack(values)}</td>' if composition else ''
        body.append(f'<tr><th scope="row">{escape(title)}</th>{first}{chart}{_cells(values[1:])}</tr>')
    return (f'<table id="{name}"><caption>{escape(caption)}</caption>'
            f'<thead><tr>{_cells(headers, "th")}</tr></thead><tbody>{"".join(body)}</tbody></table>')


def _stack(values):
    # Let the SVG coordinate system scale each day's bar to its own denominator.
    # The adjacent cells contain all values, including zeros, for nonvisual use.
    total, *counts = values
    bars = []
    x = 0
    for category, count in zip(_KEYS, counts, strict=True):
        bars.append(f'<rect class="{category}" x="{x}" width="{count}" height="12"/>')
        x += count
    return (f'<svg viewBox="0 0 {total} 12" preserveAspectRatio="none" aria-hidden="true">'
            + ''.join(bars) + '</svg>')


def _stage_table(stages):
    return _table('stages', '各阶段具备连续历史的分钟数',
                  ('阶段', '日历', '输入有效', 'H15', '共同有效'),
                  [(title, [stages[k][field] for field in ('calendar', 'input_valid', 'h15', 'common')])
                   for k, title in _STAGES.items()])


def _weekday(day):
    return '周' + '一二三四五六日'[date.fromisoformat(day['day']).weekday()]


def _policy_panel(key, policy):
    name, meaning = _POLICIES[key]
    rows = []
    for day in policy['days']:
        rows.append((_weekday(day), [day[k] for k in ('common', *_KEYS)]))
    test = policy['stages']['test']
    rows.append(('合计', [test[k] for k in ('common', *_KEYS)]))
    table = _table('daily-' + key, f'{key} · 各日共同有效分钟',
                   ('日期', '共同', '当日构成', '正常候选', '攻击', '未知'), rows, composition=True)
    lost = policy['coverage_loss']['total']['h15_to_common']
    return f"""
    <section class="policy" id="{key}" aria-labelledby="title-{key}">
      <h3 id="title-{key}">{key} · 记为{name}</h3>
      <p>{meaning}</p>
      {table}
      <p class="note">把历史窗口从 15 分钟延长至 30 分钟后，表中又少了 {lost['normal']} 分钟正常候选、{lost['attack']} 分钟攻击和 {lost['unknown']} 分钟未知。</p>
    </section>"""


def _controls():
    choices = []
    for key, (name, _) in _POLICIES.items():
        checked = ' checked' if key == 'P_U' else ''
        choices.append(f'<input type="radio" name="policy" id="show-{key}" aria-controls="{key}"{checked}>'
                       f'<label for="show-{key}">{key} · {name}</label>')
    return ''.join(choices)


def _high_table(policies):
    fields = ('minutes', 'episodes', 'longest_run', 'unresolved_minutes', 'nonoverlap_windows')
    return _table('high', '正常候选中完成记录数较高的分钟',
                  ('口径', '分钟', '片段', '最长分钟', '含未解析', '不重叠窗口'),
                  [(key, [policies[key]['high'][k] for k in fields]) for key in _POLICIES])


def _ratio(part, whole):
    return f'{part:,} / {whole:,}'


def _exclusion_tables(policies, exclusions):
    # Hold P_B fixed for the first step, and H30 fixed for the second.
    b, u = policies['P_B'], policies['P_U']
    loss = b['coverage_loss']
    days = list(zip(b['days'], u['days'], loss['days'], exclusions['days'], strict=True))
    days.append((b['stages']['test'], u['stages']['test'], loss['total'], exclusions['total']))
    path, selection = [], []
    for before, after, dropped, excluded in days:
        label = _weekday(before) if 'day' in before else '合计'
        lost = dropped['h15_to_common']['attack']
        common = before['attack']
        path.append((label, (common + lost, lost, common, excluded['attack'], after['attack'])))
        selection.append((label, [_ratio(excluded[k], before[k]) for k in ('normal', 'attack', 'high_normal')]))
    return (_table('attack-path', '按顺序区分历史不足和转为未知的攻击分钟',
                   ('日期', 'H15', '历史不足', 'H30', '转未知', 'P_U 保留'), path),
            _table('selection', '共同分钟内转为未知的分钟数及 P_B 分母',
                   ('日期', '正常候选', '攻击', '高组'), selection))


def _overlap_table(policies):
    series = [policies[k] for k in _POLICIES]
    days = list(zip(*(p['days'] for p in series), strict=True))
    days.append(tuple(p['stages']['test'] for p in series))
    rows = []
    for group in days:
        label = _weekday(group[0]) if 'day' in group[0] else '合计'
        rows.append((label, [_ratio(d['high_nonoverlap_windows'], d['high_normal']) for d in group]))
    return _table('overlap', '互不重叠窗口数上限与各口径高组分钟数', ('日期', *_POLICIES), rows)


def _stylesheet():
    path = Path(__file__).with_name('gate_view.css')
    _check_file_type(path, stat.S_ISREG)
    with path.open(encoding='utf-8') as source:
        text = source.read(32769)
    # The shipped stylesheet is inline text in a raw-text HTML element.
    if not 0 < len(text) <= 32768 or '<' in text or '@import' in text.lower() or 'url(' in text.lower():
        raise ValueError('INVALID_STYLE')
    return text


def render() -> str:
    """Use the same fixed-input validation and counts as the supply CLI."""
    report = load_supply()
    if (report['schema'] != 'G13U_AGGREGATE_SUPPLY_V1' or report['gate'] != 'BLOCKED'
            or report['formal_experiments'] != 'NOT_RUN' or report['model_common_valid_minutes'] is not None):
        raise ValueError('UNSUPPORTED_GATE_REPORT')
    policies = report['policies']
    unknown = policies['P_U']
    high = unknown['high']
    stages = unknown['stages']
    test = stages['test']
    friday = unknown['days'][-1]
    exclusions = report['exclusions']['total']
    path, selection = _exclusion_tables(policies, report['exclusions'])
    cal = report['calibration']
    panels = ''.join(_policy_panel(k, policies[k]) for k in _POLICIES)
    style = _stylesheet()
    digest = base64.b64encode(sha256(style.encode()).digest()).decode('ascii')
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Data Gate · G13U 分钟供应审计</title>
<style>{style}</style>
</head>
<body>
<main>
  <header>
    <div class="mast"><b>DATA GATE　/　S2</b><span>CICIDS2017 improved　·　G13U</span></div>
    <div class="headline"><h1>哪些分钟能用于评价？</h1><strong class="status">BLOCKED</strong></div>
    <p>测试段有 <b>{test['common']:,}</b> 分钟同时满足两种历史要求。标签口径与主数据尚未选定，真实模型未运行，误报率与漏报率不可计算。</p>
  </header>

  <section class="supply">
    <h2><span>01</span>四个阶段各有多少可用分钟？</h2>
    <div class="split">
      {_stage_table(stages)}
      <div class="notes">
        <p><b>共同有效</b>　当前输入和此前 15 分钟有效即满足 H15。再要求此前 30 分钟也连续有效，才计入最后一列。分段和缺口处重新计时。</p>
        <p><b>验证段只有正常候选</b>　无法比较攻击检出效果。训练与校准要求当前及所需历史均为正常候选。</p>
        <p><b>测试段只看当前标签</b>　不按标签清除测试历史。这里统计源记录供应，未经过模型预处理。</p>
      </div>
    </div>
  </section>

  <section>
    <h2><span>02</span>如何处理 Attempted 记录？</h2>
    <div class="split">
      <fieldset>
        <legend>切换审计口径，仅改变显示</legend>
        {_controls()}
        {panels}
      </fieldset>
      <aside>
        <h3>哪些分钟被归入未知？</h3>
        <p>与 P_B 相比，P_U 将 <b>{test['unknown']}</b> 分钟归入未知。其中包含明确攻击，评价分母随之改变。</p>
        <dl>
          <div><dt>攻击转为未知</dt><dd>{exclusions['attack']} / {exclusions['attack_reference']:,}</dd></div>
          <div><dt>正常候选转为未知</dt><dd>{exclusions['normal']} / {exclusions['normal_reference']:,}</dd></div>
          <div><dt>周五未知 / 共同有效</dt><dd>{friday['unknown']} / {friday['common']}</dd></div>
        </dl>
        <p class="note">此栏固定比较 P_U 与 P_B。不能按未来的检测效果反选标签口径。</p>
      </aside>
    </div>
    <details>
      <summary>逐日核对哪些分钟因历史不足或标签未知被排除</summary>
      <div class="split">
        <div>
          <h3>攻击分钟如何减少？</h3>
          <p>先在 P_B 下把窗口从 15 分钟延长到 30 分钟，再对共同分钟应用 P_U。H30 的分钟已在 H15 中，两列不能相加。</p>
          {path}
        </div>
        <div>
          <h3>同样的历史要求，哪些分母变小？</h3>
          <p>各格为转入未知的分钟数 / P_B 原有分钟数。高组已包含在正常候选内。表内变化不代表模型漏检。</p>
          {selection}
        </div>
      </div>
    </details>
  </section>

  <section>
    <h2><span>03</span>能据此判断持续高负载吗？</h2>
    <div class="split">
      <div>
        <p>训练段正常候选的每分钟完成记录数，第 90 百分位为 <b>{high['threshold']:,.1f}</b> 条。测试段正常候选须严格超过这个数才进入高组。</p>
        {_high_table(policies)}
        <p class="note">“含未解析”指含协议 0 记录的高组分钟数。最长片段只有 {high['longest_run']} 分钟，无法代表持续业务高负载。</p>
      </div>
      <div class="notes">
        <p><b>分母很小</b>　以 P_U 的 {high['minutes']} 分钟为例，若多报一分钟，比例就会变动约 {high['one_minute_pp']:.2f} 个百分点。此处只说明分辨率。</p>
        <p><b>校准数据有限</b>　若 {cal['n']} 个合格分钟都有分数，线性 Q99 只用排序后的第 {cal['lower_rank']} 和 {cal['upper_rank']} 位插值，实际得分阈值尚未计算。</p>
        <p><b>不重叠窗口</b>　含当前分钟和此前 30 分钟。校准段最多 {cal['nonoverlap_windows']} 个互不重叠的窗口。表中按各口径的高组终点同样计数，均不能当作独立样本数。</p>
      </div>
    </div>
    <details>
      <summary>逐日核对高组的历史重叠</summary>
      <div class="split">
        {_overlap_table(policies)}
        <p>各格为互不重叠的 31 分钟窗口数上限 / 高组分钟数。同一连续区间内，相邻两分钟的窗口共享 30 分钟输入。此表仅说明窗口重叠程度，没有删去任何分钟。</p>
      </div>
    </details>
  </section>

  <footer>
    <b>仅离线审计　·　正式实验 NOT_RUN</b>
    <p>范围限于作者发布的源记录。2017 年 7 月 3 日用于训练、验证和校准，4 至 7 日分日测试。
    时间按源文件解释，开始时刻加持续时间仅近似完成时刻，实际导出延迟、采集完整性及精确生成版本仍待核实。</p>
    <p>复算日期 2026-10-28　·　证据 2026-10-24-c17-g13u-audit.json<br>
    聚合 JSON 的 SHA-256（LF） <code>{escape(report['source_sha256'])}</code></p>
  </footer>
</main>
</body>
</html>
"""


def _check_file_type(path, predicate):
    info = path.lstat()
    if not predicate(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError('INVALID_PATH')


def _output_path(name):
    # Exclusive creation only. Never accept a URL, UNC/ADS or a redirected parent.
    path = Path(name)
    if (path.suffix.lower() != '.html' or name.startswith(('//', '\\', '-'))
            or (path.drive and not path.is_absolute()) or ':' in name[len(path.drive):] or '..' in path.parts):
        raise ValueError('INVALID_OUTPUT')
    path = path.absolute()
    if os.name == 'nt':
        import ctypes
        # Exclude mapped network drives as well as explicit UNC paths.
        if (path.drive.startswith('\\') or ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in (2, 3, 6)
                or any(_reserved(p) for p in path.parts[1:])):
            raise ValueError('INVALID_OUTPUT')
    for parent in reversed(path.parents):
        _check_file_type(parent, stat.S_ISDIR)
    return path


def _reserved(part):
    # os.path.isreserved was added in Python 3.13.
    if hasattr(os.path, 'isreserved'):
        return os.path.isreserved(part)
    return Path(part).is_reserved()


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args in (['--help'], ['-h']):
        print(__doc__)
        return 0
    try:
        if len(args) != 2 or args[0] != '--output':
            raise ValueError('INVALID_ARGUMENTS')
        dest = _output_path(args[1])
        page = render().encode('utf-8')
        with dest.open('xb') as output:
            output.write(page)
    except (ValueError, OSError, KeyError, TypeError, IndexError):
        print('GATE_VIEW_UNAVAILABLE', file=sys.stderr)
        return 2
    print('GATE_VIEW_CREATED')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
