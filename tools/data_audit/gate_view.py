"""Make a standalone HTML file from the pinned G13U aggregate and pilot design.

Usage: python -m tools.data_audit.gate_view --output NEW.html
Use a new filename in an existing, trusted local directory. No dataset,
report path, executable template or model input is accepted.
"""
from __future__ import annotations

import base64
from datetime import date, datetime, timedelta
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
import stat
import sys

_ROOT = Path(__file__).resolve().parents[2]
_DESIGN_FILE = _ROOT / 'docs/research/2026-12-21-pilot-design.json'
if __name__ == '__main__' and not __package__:
    # Keep the legacy script entry point as well as the documented -m command.
    sys.path.insert(0, str(_ROOT))

from tools.data_audit.gate_supply import load_supply


_STAGES = {'train': '训练', 'validation': '验证', 'calibration': '校准', 'test': '测试'}
_POLICIES = {
    'P_U': ('未知', '含 Attempted 的分钟全部记为未知，即使同一分钟有明确攻击。'),
    'P_B': ('正常', 'Attempted 记录按正常计。同一分钟若有明确攻击，仍记为攻击。'),
    'P_A': ('攻击', 'Attempted 记录按攻击计。这里的攻击包括相关尝试，不能推断攻击成功。'),
}
_KEYS = ('normal', 'attack', 'unknown')
_LINEAGE = {'rows': '原始记录', 'outside': '区间外', 'registered': '区间内完成',
            'cross_partition': '跨界', 'eligible': '逐行合格', 'common': '共同有效分钟'}

# Keep the shared stylesheet byte-stable for the saved IF report.
_GATE_STYLE = """
nav ol {
  list-style: none;
  margin: 0 0 18px;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 6px;
}
nav a {
  display: block;
  padding: 9px 3px;
  border: 1px solid var(--line);
  border-radius: 7px;
  background: white;
  color: var(--blue);
  font-size: .86rem;
  text-align: center;
  text-underline-offset: .2em;
}
nav a:hover { background: #edf3fa }
nav a:focus-visible, h2:focus-visible { outline: 3px solid var(--blue); outline-offset: 2px }
@media screen {
  h2[id] { scroll-margin-top: 2rem }
  h2:target { color: var(--blue); text-decoration: underline; text-underline-offset: .2em }
}
@media screen and (max-width: 900px) {
  nav ol { grid-template-columns: repeat(4, minmax(0, 1fr)) }
}
@media screen and (max-width: 510px) {
  nav ol { grid-template-columns: repeat(2, minmax(0, 1fr)) }
  nav a { text-align: left; padding-left: 12px }
}
.population {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
  margin: 22px 0 12px;
}
.population > div { display: block; padding: 0; border: 0 }
.population dt { font-size: .86rem; color: var(--muted) }
.population dd { color: var(--blue); font-size: 1.7rem; line-height: 1.45 }
.population .pending { color: #912f28; font-size: 1.18rem; line-height: 2.1 }
#decisions { table-layout: fixed }
#decisions th, #decisions td { text-align: left; white-space: normal; vertical-align: top }
#decisions th:first-child { width: 9rem }
#decisions thead th:nth-child(2) { width: 6rem }
#decisions td:first-of-type { font-weight: bold; color: var(--blue) }
#decisions tr:nth-last-child(-n+2) td:first-of-type { color: #912f28 }
#validation-normal { margin-top: 18px }
#validation-normal th:first-child { white-space: normal }
#occupancy thead th { white-space: normal; vertical-align: bottom }
#lineage tbody tr:last-child { background: var(--paper); font-weight: bold }
#lineage td:last-child { color: var(--blue); font-weight: bold }
#history-labels tbody tr:nth-child(3) { background: var(--paper); font-weight: bold }
#history-labels tbody tr:nth-last-child(-n+2) th { padding-left: 18px; font-weight: normal }
#history-labels th:first-child { white-space: normal }
@media screen and (max-width: 780px) {
  #lineage, #lineage tbody { display: block }
  #lineage thead { position: absolute; width: 1px; height: 1px; clip-path: inset(50%); overflow: hidden }
  #lineage tbody tr { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)) }
  #lineage tbody th { grid-column: 1 / -1; background: var(--paper) }
  #lineage td { text-align: left; padding: 7px 8px }
  #lineage td::before { display: block; font-size: .76rem; font-weight: normal; color: var(--muted) }
}
@media (max-width: 780px) {
  .population { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px }
  .population dt { font-size: .8rem }
  .population dd { font-size: 1.35rem }
  .population .pending { font-size: 1rem; line-height: 1.9 }
  #decisions th:first-child { width: 5.5rem }
  #decisions thead th:nth-child(2) { width: 4rem }
}
@media (max-width: 480px) {
  #decisions th:first-child { width: 3.95rem }
  #decisions thead th:nth-child(2) { width: 3.1rem }
  #decisions td, #decisions th { padding: 9px 3px }
  #decisions td:last-child { overflow-wrap: anywhere }
  #history-labels td, #history-labels th { font-size: .75rem; padding: 8px 2px }
  #history-labels tbody tr:nth-last-child(-n+2) th { padding-left: 8px }
}
@media screen and (max-width: 480px) {
  #lineage tbody tr { grid-template-columns: repeat(2, minmax(0, 1fr)) }
}
@media print {
  nav { display: none }
  h2, h3, summary, thead { break-after: avoid-page }
  h2:focus-visible { outline: none }
  tr, .notes p { break-inside: avoid-page }
  p { orphans: 2; widows: 2 }
  main > section:nth-of-type(2) { break-inside: avoid }
  main > section:nth-of-type(3) { break-inside: auto }
  .population { grid-template-columns: repeat(4, minmax(0, 1fr)) }
  #decisions th:first-child { width: 9rem }
  #decisions thead th:nth-child(2) { width: 6rem }
}
"""
# Repeat the column names above their values in the narrow-screen layout.
_GATE_STYLE += '@media screen and (max-width: 780px) {\n' + ''.join(
    f'#lineage td:nth-of-type({i})::before {{ content: "{name}" }}\n'
    for i, name in enumerate(_LINEAGE.values(), 1)) + '}\n'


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


def _validation_block(stage):
    invalid = stage['calendar'] - stage['input_valid']
    current, full = stage['normal'], stage['full_history_normal']
    table = _table('validation-normal', '验证段共同有效分钟中的正常候选',
                   ('验证段正常候选', '分钟数'),
                   [('只要求当前分钟正常', [current]), ('当前及此前 30 分钟均正常', [full])])
    note = '本次审计中，两种口径的计数恰好相同。' if current == full else ''
    return table + f'<p class="note">验证段有 {invalid:,} 个分钟桶输入无效，两种口径都不计入。{note}</p>'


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


def _reviewed_aggregate(module, report, design, schema, scope):
    from tools.data_audit import gate_profile

    audit = module.load_report()
    body = {k: v for k, v in audit.items() if k != 'report_sha256'}
    if (audit.get('report_sha256') != module.REVIEWED_SHA256
            or gate_profile._profile_digest(body) != module.REVIEWED_SHA256
            or audit['schema'] != schema or audit['scope'] != scope
            or audit['profile_sha256'] != design['profile_sha256']
            or audit['supply_sha256'] != report['source_sha256']
            or audit['gate'] != 'BLOCKED' or audit['execution_permitted'] is not False
            or audit['model_common_valid_minutes'] is not None
            or audit['model_execution'] != 'NOT_RUN' or audit['formal_experiments'] != 'NOT_RUN'
            or audit['source_authentication'] != 'NOT_AUTHENTICATED'):
        raise ValueError('INCONSISTENT_GATE_AGGREGATE')
    return audit


def _zero_bounds(report, design, joint_digest):
    from tools.data_audit import gate_zero

    audit = _reviewed_aggregate(gate_zero, report, design,
                                'G13U_ZERO_RECORDS_V1', 'CONDITIONAL_RELEASE_AGGREGATES_ONLY')
    if (audit['cross_sha256'] != joint_digest or audit['minute_assignments'] is not None
            or audit['bounds']['scope'] != 'NECESSARY_COUNT_BOUNDS_ONLY'):
        raise ValueError('INCONSISTENT_GATE_ZERO')
    return audit['zero']['eligible'], audit['bounds']


def _occupancy_view(report, design):
    from tools.data_audit import gate_unresolved

    audit = _reviewed_aggregate(gate_unresolved, report, design,
                                'G13U_UNRESOLVED_OCCUPANCY_V1', 'PUBLISHED_MINUTE_AGGREGATES_ONLY')
    if audit['physical_protocol'] != 'UNRESOLVED':
        raise ValueError('INCONSISTENT_GATE_OCCUPANCY')
    view = audit['view']
    common, occupied = view['test_common'], view['test_occupied']
    if not 0 <= occupied <= common or set(view['policies']) != set(_POLICIES):
        raise ValueError('INCONSISTENT_GATE_OCCUPANCY')
    for window in (15, 30):
        low, high = view[f'past_{window}']
        if not 1 <= low <= high <= window:
            raise ValueError('INCONSISTENT_GATE_OCCUPANCY')
    # The shorter prior window is contained in the longer one at every endpoint.
    if any(not 0 <= b - a <= 15 for a, b in zip(view['past_15'], view['past_30'], strict=True)):
        raise ValueError('INCONSISTENT_GATE_OCCUPANCY')
    for key in _POLICIES:
        policy = report['policies'][key]
        test, high = policy['stages']['test'], policy['high']
        row = view['policies'][key]
        if (common != test['common'] or row['high'] != high['minutes']
                or row['high_occupied'] != high['unresolved_minutes']
                or row['ordinary'] != high['ordinary_minutes']
                or not 0 <= row['ordinary_occupied'] <= row['ordinary']
                or row['high_clear'] != row['high'] - row['high_occupied']
                or row['high_clear_with_prior'] != row['high_clear']):
            raise ValueError('INCONSISTENT_GATE_OCCUPANCY')
    return view


def _occupancy_table(view):
    rows = []
    for key in _POLICIES:
        row = view['policies'][key]
        rows.append((key, [_ratio(row['high_occupied'], row['high']),
                           _ratio(row['ordinary_occupied'], row['ordinary']),
                           _ratio(row['high_clear_with_prior'], row['high_clear'])]))
    return _table('occupancy', '测试正常候选中源协议字段为 0 的分钟与各自分母',
                  ('口径', '高组当前含 0', '普通组当前含 0', '高组当前无 0 但 H30 含 0'), rows)


def _direction_note(report, design, occupied):
    from tools.data_audit import gate_direction

    audit = _reviewed_aggregate(gate_direction, report, design,
                                'G13U_DIRECTION_CHECK_V1', 'AGGREGATE_DIRECTION_BOUNDS_ONLY')
    backward = audit['backward']
    empty, zero = backward['empty_bwd'], backward['zero_bwd_length']
    lower, minutes = backward['has_bwd_zero_length_min'], backward['common_code0_minutes_min']
    excess = backward['daily_excess']
    if (audit['physical_protocol'] != 'UNRESOLVED' or audit['script_matches_report'] is not False
            or audit['assumptions'] != list(gate_direction._ASSUMPTIONS)
            or any(audit[k] is not None for k in ('generator_commit_binding', 'generator_configuration_binding',
                                                 'score_changes'))
            or any(type(n) is not int for n in (empty, zero, lower, minutes, occupied))
            or not 0 <= empty < zero or zero - empty != lower
            or type(excess) is not list or len(excess) != 5 or any(type(n) is not int or n < 0 for n in excess)
            or not 0 < minutes == occupied - sum(excess[1:])):
        raise ValueError('INCONSISTENT_GATE_DIRECTION')
    return f"""<details>
      <summary>第 13 维为什么要看反向包数？</summary>
      <div class="split">
        <p>第 13 维统计每分钟反向包数为 0 的记录数。举例说，某条记录有一个反向包，
          即使反向总长度和反向头长都为 0，也不计入这一维。</p>
        <p>五天的外部汇总中，反向总长度为 0 的有 {zero:,} 条，反向包数为 0 的有 {empty:,} 条。
          两者相减可知，至少 {lower:,} 条记录有反向包，但反向总长度为 0。</p>
      </div>
      <p class="note">假设内外汇总对应同一批记录，且源协议字段为 0 或没有反向包时，反向头长都为 0。
        则字段为 0 但有反向包的记录，四个测试日合计至多 {sum(excess[1:]):,} 条。
        即使每条单独占一分钟，仍有至少 {minutes:,} 个共同测试分钟的第 13 维计入了源协议字段为 0 的记录。不能据此判断评分是否改变。</p>
    </details>"""


def _lineage_view(report, design):
    from tools.data_audit import gate_lineage

    audit = _reviewed_aggregate(gate_lineage, report, design,
                                'G13U_DAILY_LINEAGE_V1', 'PUBLISHED_SOURCE_AND_SEGMENT_AGGREGATES_ONLY')
    view = audit['view']
    # Monday contributes three independent segments. The four test dates
    # remain separate and cannot borrow history from the preceding day.
    common = {}
    for segment in design['segments']:
        day = segment['start'][:10]
        common[day] = common.get(day, 0) + segment['h30']
    days = view['days']
    if [row['day'] for row in days] != list(common):
        raise ValueError('INCONSISTENT_GATE_LINEAGE')
    for row in days:
        if (row['rows'] != row['outside'] + row['registered']
                or row['registered'] != row['cross_partition'] + row['eligible']
                or row['common'] != common[row['day']]):
            raise ValueError('INCONSISTENT_GATE_LINEAGE')
    if any(view[k] != sum(row[k] for row in days) for k in _LINEAGE):
        raise ValueError('INCONSISTENT_GATE_LINEAGE')
    return view


def _lineage_table(view):
    rows = [(day['day'][5:] + ' ' + _weekday(day), [day[k] for k in _LINEAGE]) for day in view['days']]
    rows.append(('合计', [view[k] for k in _LINEAGE]))
    return _table('lineage', '每日来源记录条数及共同有效分钟数', ('日期', *_LINEAGE.values()), rows)


def _timing_note(report, design):
    from tools.data_audit import gate_timing

    audit = _reviewed_aggregate(gate_timing, report, design,
                                'G13U_RELEASE_TIMING_V1', 'CONDITIONAL_PACKET_CLOCK_ONLY')
    records, later = audit['unresolved_rows'], audit['timeout']['later_trigger_min']
    common, crossing = audit['common_test_minutes'], audit['crossing']
    floor, days = crossing['h30_min'], crossing['daily_h30_min']
    totals = [s['h30'] for s in design['segments'] if s['role'] == 'test']
    if (audit['physical_protocol'] != 'UNRESOLVED' or audit['assumptions'] != list(gate_timing._ASSUMPTIONS)
            or any(audit[k] is not None for k in ('generator_commit_binding', 'generator_configuration_binding',
                                                 'export_delay_us', 'affected_minute_ids', 'score_changes'))
            or any(type(n) is not int for n in (records, later, common, floor))
            or not 0 < later <= records or not 0 < floor <= common == sum(totals)
            or type(days) is not list or len(days) != 4 or len(totals) != 4
            or any(type(n) is not int or not 0 <= n <= cap for n, cap in zip(days, totals, strict=True))
            or sum(days) != floor):
        raise ValueError('INCONSISTENT_GATE_TIMING')
    daily = '、'.join(map(str, days))
    return f"""<p><b>按包时间推算</b>　若满足下列生成条件，{common:,} 个共同测试分钟中，
      <b>至少 {floor} 个分钟</b>含有跨分钟释放的协议字段为 0 的记录。流的最后一个包在本分钟，释放不早于下一分钟的起点。
      周二至周五分别至少为 {daily} 个分钟。无法据此确定具体分钟、实际写出时刻或评分是否改变。</p>
    <details>
      <summary>为什么等到后续包才释放，仍可能不跨分钟？</summary>
      <div class="split">
        <p><b>推算条件</b>　假设逐日单文件、按包时间顺序处理，每天只用一个流生成器且不重置。
          源协议字段为 0 的记录走所查 IPv4 实现的 DEFAULT 分支，流标识和双向键关系不变。
          五天共用同一整数微秒超时值，起点和时长精确保留，流记录不重复写出。实际生成版本和配置未确认。</p>
        <p>后续同键包与首包的时间差严格大于超时值时，生成器才释放前一条流记录。其余流在文件尾释放。
          五天源协议字段为 0 的 {records:,} 条记录中，至少 {later:,} 条由后续同键包触发。</p>
      </div>
      <p class="note"><b>人工示例</b>　假设超时值为 120 秒。首包恰在整分钟，末包在首包后 119 秒，
        触发包在首包后 120 秒零 1 微秒，两包跨分钟。整条时间线后移 2 秒，末包和触发包就落在同一分钟内。</p>
    </details>"""


def _witness_note(report, design):
    from traffic_anomaly.release_minute_contract import _same
    from tools.data_audit import gate_benchmark, gate_witness

    audit = _reviewed_aggregate(gate_witness, report, design,
                                'G13U_EXTERNAL_MANIFEST_CHECK_V1', 'THIRD_PARTY_RECORDED_METADATA_ONLY')
    projects = audit['distinct_third_party_projects']
    matched = audit['files']['matched']
    groups = audit['counts']['matched_groups']
    if (audit['source'] != 'Prohori' or audit['official_checksum'] is not None
            or audit['current_files_checked'] is not False or audit['generator_commit_binding'] is not None
            or audit['generator_configuration_binding'] is not None or audit['relabelled'] is not False
            or audit['upstream_text_read_at_runtime'] is not False or type(projects) is not int or projects != 1
            or type(matched) is not int or matched != 6 or type(groups) is not int or groups != 16):
        raise ValueError('INCONSISTENT_GATE_WITNESS')
    second = _reviewed_aggregate(gate_benchmark, report, design,
                                 'G13U_BENCHMARK_CHECK_V1', 'PUBLISHED_AGGREGATES_ONLY')
    counts, fields = second['counts'], second['fields']
    days, unique = counts['daily_pairs'], counts['unique_pairs']
    negatives, affected = fields['header_negatives'], fields['header_rows_bounds']
    if (second['source'] != 'nids-xai-benchmark' or second['project_independence'] != 'UNKNOWN'
            or second['previous_manifest_sha256'] != audit['report_sha256'] or second['relabelled'] is not False
            or second['official_checksum'] is not None or second['current_files_checked'] is not False
            or second['script_matches_report'] is not False or not _same(second['matched_files'], matched)
            or second['reported_script_sha256'] == second['published_script_sha256']
            or not _same(days, [1, 6, 16, 15, 5]) or not _same(unique, 39)
            or not _same(counts['matched_daily_pairs'], sum(days)) or not _same(counts['matched_groups'], groups)
            or not _same(negatives, [309, 472]) or not _same(affected, [max(negatives), sum(negatives)])):
        raise ValueError('INCONSISTENT_GATE_BENCHMARK')
    return ('<p class="note"><b>第三方元信息旁证</b>　Prohori 和 nids-xai-benchmark 两个项目记录的 '
            f'{matched} / 6 个文件（1 个 ZIP、5 个 CSV）与本项目历史清单的名称、字节数和校验值均一致。'
            '前者的代码和文档引用同一位维护者的测量。两份清单不能证明有两次独立采集。</p>'
            f'<p><b>第二份报告</b>　按日核对的 {sum(days)} 组标签与尝试类别计数一致，跨日合并后有 {unique} 种组合。'
            '报告声明的脚本摘要与该提交中的脚本摘要不符，无法确认实际运行的版本。</p>'
            f'<p class="note">该报告列出的正向和反向头长负值分别为 {negatives[0]} 和 {negatives[1]} 个，'
            f'可能涉及 {affected[0]}–{affected[1]} 条记录。这两列未直接用于构造特征，但全行查重时会计入，改值可能改变查重结果。</p>'
            '<p class="note">已查材料中未找到数据集作者公布的校验值。本次比对未复查当前文件。</p>')


def _history_view(report, design):
    from tools.data_audit import gate_history

    audit = _reviewed_aggregate(gate_history, report, design,
                                'G13U_TEST_HISTORY_V1', 'PUBLISHED_NORMAL_HISTORY_COUNTS_ONLY')
    view = audit['view']
    if set(view) != set(_POLICIES) or audit['history_used_to_restrict_test'] is not False:
        raise ValueError('INCONSISTENT_GATE_HISTORY')
    for key, row in view.items():
        test = report['policies'][key]['stages']['test']
        near_min, near_max = row['near']
        far_min, far_max = row['far_only']
        affected = row['affected']
        # Both groups use the same current-normal endpoints. Opposite
        # bounds must add to the known number of non-normal histories.
        if (audit['source_common_test_minutes'] != test['common']
                or row['current'] != test['normal'] or row['full'] != test['full_history_normal']
                or affected != row['current'] - row['full']
                or not 0 <= near_min <= near_max <= affected
                or not 0 <= far_min <= far_max <= affected
                or near_min + far_max != affected or near_max + far_min != affected):
            raise ValueError('INCONSISTENT_GATE_HISTORY')
    return view


def _alignment_note(report, design):
    from tools.data_audit import gate_alignment

    audit = _reviewed_aggregate(gate_alignment, report, design,
                                'G13U_RELATIVE_CLOCK_V1', 'HISTORY_PREFIX_AND_NECESSARY_SHIFT_BOUNDS_ONLY')
    history, spans, whole = audit['history'], audit['shift_us']['intervals'], audit['whole_minutes']
    first, last = history['friday_first_non_normal'], history['friday_last_non_normal_at_least']
    required, early = history['friday_required_h30'], history['tuesday_first_non_normal']
    u, b = (report['policies'][k]['days'][-1] for k in ('P_U', 'P_B'))
    common = u['common']
    if (audit['history_used_to_restrict_test'] is not False or audit['relabelled'] is not False
            or history['author_clock_assumed'] is not False or audit['sufficiency_established'] is not False
            or audit['absolute_timezone'] is not None or audit['actual_shift_us'] is not None
            or any(type(v) is not int for v in (first, last, required, early, history['friday_endpoints'],
                                                history['friday_p_b_full']))
            or not 0 < first == u['full_history_normal'] < last == common - 16
            or history['friday_endpoints'] != common or history['friday_p_b_full'] != b['full_history_normal']
            or b['common'] != common or required != common - b['full_history_normal']
            or not -30 <= early < 0
            or type(spans) is not list or len(spans) != 2
            or any(type(s) is not list or len(s) != 2 or any(type(x) is not int for x in s) for s in spans)
            or type(whole) is not list or not whole or any(type(x) is not int for x in whole)):
        raise ValueError('INCONSISTENT_GATE_ALIGNMENT')
    (lo, left), (right, hi) = spans
    unit = 60_000_000
    # The displayed whole-minute range must have no gap even across the two
    # closed microsecond intervals. Do not round the endpoints to minutes.
    if (not lo <= left < right <= 0 <= hi or lo > -unit
            or whole[0] != -(-lo // unit) or whole[-1] != hi // unit
            or any(x != whole[0] + i or left < x * unit < right for i, x in enumerate(whole))):
        raise ValueError('INCONSISTENT_GATE_ALIGNMENT')
    ranges = '、'.join(f'{low:+,} 至 {high:+,}'.replace('-', '−') for low, high in spans)
    return f"""<p><b>周五的 {common} 个共同测试分钟</b>　按 P_U，前 {first} 个整窗正常（下标 0 至 {first - 1}），第 {first + 1} 个为攻击或未知。
      这个结论不依赖作者规则的时钟。在下列假设下，尚不能排除的整分钟偏移只剩 −{-whole[0]} 至 {whole[-1]} 分钟。</p>
    <details>
      <summary>如何确定周五的顺序？为什么时差只能排除一部分？</summary>
      <div class="split">
        <p><b>从标签计数看顺序</b>　周五开头的 30 个预热分钟全为正常候选。首次出现攻击或未知后，
          若再有连续 16 个正常分钟，第 16 个就会落在“仅前 16–30 分钟”一组。周五该组为零，
          所以整窗正常只能出现在开头。</p>
        <p><b>用规则时间核对</b>　假设非正常标签来自同日修订规则，类别、微秒起点和每天的时长范围可靠。
          给规则时间加上偏移，各日用同一偏移量，再推算可能的完成分钟。周五按 P_B 有 {required} 个窗口含明确攻击，
          覆盖不到这么多窗口的偏移可以排除。</p>
      </div>
      <p class="note">结合周二与周五的计数，尚不能排除的偏移分两段，单位为微秒，两端都包含。
        {ranges}。未证明每个值都可行，不能确认实际偏移或绝对时区。未更改标签。</p>
    </details>"""


def _high_history_note(report, design):
    from tools.data_audit import gate_alignment, gate_cross, gate_high_history

    audit = _reviewed_aggregate(gate_high_history, report, design,
                                'G13U_HIGH_HISTORY_V1', 'HIGH_COUNT_HISTORY_CONSTRAINTS_ONLY')
    example = audit['example']
    current, prior, gap = example['current'], example['prior'], example['gap']
    lag = example['latest_explicit_lag']
    if (audit['alignment_sha256'] != gate_alignment.REVIEWED_SHA256
            or audit['joint_sha256'] != gate_cross.REVIEWED_SHA256
            or audit['sufficiency_established'] is not False
            or 'example.latest_explicit_lag' not in audit['conditional_fields']
            or audit['history_used_to_restrict_test'] is not False or audit['relabelled'] is not False
            or any(audit[k] is not None for k in ('absolute_timezone', 'actual_shift_us', 'score_changes'))
            or example['prior_only_in'] != 'P_B' or type(gap) is not int or not 0 < gap <= 15
            or type(lag) is not list or len(lag) != 2 or any(type(n) is not int for n in lag)
            or not 15 < lag[0] <= lag[1] <= 30):
        raise ValueError('INCONSISTENT_GATE_HIGH_HISTORY')
    try:
        now, before = (datetime.strptime(s, '%H:%M') for s in (current, prior))
    except (TypeError, ValueError):
        raise ValueError('INCONSISTENT_GATE_HIGH_HISTORY') from None
    if (current != now.strftime('%H:%M') or prior != before.strftime('%H:%M')
            or now - before != timedelta(minutes=gap) or now.hour * 60 + now.minute < lag[1]):
        raise ValueError('INCONSISTENT_GATE_HIGH_HISTORY')
    earliest, latest = ((now - timedelta(minutes=n)).strftime('%H:%M') for n in reversed(lag))
    return f"""<details>
      <summary>周五 {current} 算正常，为什么还要保留之前的攻击和未知分钟？</summary>
      <p>按源钟面的名义完成时间，{current} 这一分钟的完成记录数较高，三种口径都把它列为高组正常候选。</p>
      <div class="split">
        <p><b>不用假设作者时钟</b>　早 {gap} 分钟的 {prior} 只有 P_B 把它列入高组。三种口径的高组门槛相同，
          所以该分钟有 Attempted，但没有明确攻击。对这同一分钟，P_U 记为未知，P_A 记为攻击。</p>
        <p><b>加上时钟假设</b>　若同日修订规则、统一相对偏移和时长范围等条件成立，最近一次明确攻击在
          {earliest} 至 {latest}，距当前 {lag[0]} 至 {lag[1]} 分钟。因此 P_B 的前 15 分钟全为正常候选，前 30 分钟含明确攻击。</p>
      </div>
      <p class="note">若按测试标签删掉历史分钟，同一段流量就会随口径改变输入。这里保留相同的历史输入，
        只切换标签解释。仅凭这些记录不能判断是否误报。</p>
    </details>"""


def _history_table(view):
    def bounds(pair):
        low, high = pair
        return low if low == high else f'{low:,}–{high:,}'

    rows = [(label, [view[key][field] for key in _POLICIES]) for field, label in (
        ('current', '当前正常'), ('full', '整窗正常'), ('affected', '历史含攻击或未知'))]
    rows.extend((label, [bounds(view[key][field]) for key in _POLICIES]) for field, label in (
        ('near', '前 1–15 分钟'), ('far_only', '仅前 16–30 分钟')))
    return _table('history-labels', '共同有效测试分钟中当前正常的分钟数及其历史标签',
                  ('测试分钟', *_POLICIES), rows)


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


def _review(report):
    # The IF page imports the presentation helpers, never this core dependency.
    from tools.data_audit import gate_design, gate_profile
    from tools.data_audit.c17_improved import _local_file

    design = gate_design.review()
    # Match the exact published CLI output, including the review-only fields.
    # Only line endings may differ across checkouts.
    path = _local_file(_DESIGN_FILE)
    with path.open('rb') as stream:
        published = stream.read(65537)
    expected = (json.dumps(design, sort_keys=True, indent=2, allow_nan=False) + '\n').encode()
    if (len(published) > 65536 or published.replace(b'\r\n', b'\n') != expected
            or report['scope'] != 'RELEASED_RECORD_HISTORY_SUPPLY_ONLY'
            or report['hash_basis'] != 'PUBLISHED_AUDIT_JSON_LF'
            or report['source_sha256'] != gate_profile.PINS['2026-10-24-c17-g13u-audit.json']):
        raise ValueError('UNSUPPORTED_GATE_REPORT')

    # Compare the common history supply before applying any label exclusions.
    # Daily and stage totals refer to the same test population.
    fields = (('calendar_minutes', 'calendar'), ('input_valid', 'input_valid'),
              ('h15', 'h15'), ('h30', 'common'))
    groups = {role: [s for s in design['segments'] if s['role'] == role] for role in _STAGES}
    for key in _POLICIES:
        policy = report['policies'][key]
        for role, group in groups.items():
            stage = policy['stages'][role]
            for source, field in fields:
                if type(stage[field]) is not int or stage[field] != sum(s[source] for s in group):
                    raise ValueError('INCONSISTENT_GATE_SUPPLY')
        for segment, day in zip(groups['test'], policy['days'], strict=True):
            if (day['day'] != segment['start'][:10]
                    or any(type(day[f]) is not int or day[f] != segment[s] for s, f in fields)):
                raise ValueError('INCONSISTENT_GATE_SUPPLY')
        # The pinned audit reports no attacks or unknowns on common validation
        # minutes. Check both definitions independently before stating equality.
        validation = policy['stages']['validation']
        if (any(type(validation[k]) is not int for k in (*_KEYS, 'full_history_normal', 'eligible_normal'))
                or validation['attack'] or validation['unknown']
                or validation['normal'] != validation['common']
                or validation['full_history_normal'] != validation['common']
                or validation['eligible_normal'] != validation['full_history_normal']):
            raise ValueError('INCONSISTENT_GATE_SUPPLY')
        # Each test minute contributes to exactly one of three label counts.
        test = policy['stages']['test']
        for row in (*policy['days'], test):
            if (any(type(row[k]) is not int or row[k] < 0 for k in _KEYS)
                    or sum(row[k] for k in _KEYS) != row['common']):
                raise ValueError('INCONSISTENT_GATE_SUPPLY')
        if any(test[k] != sum(day[k] for day in policy['days']) for k in _KEYS):
            raise ValueError('INCONSISTENT_GATE_SUPPLY')
    return design


def _decisions(design):
    statuses = {'PROPOSED': '待确定', 'NOT_APPROVED': '未批准'}
    rows = (
        ('D1', '标签口径', '建议以 P_U 为主，同时报告 P_B、P_A 和逐日分母。须在查看预测前确定。'),
        ('D2', '试点范围', '限于已发布的五天记录。完成记录数高的分钟较少，难以判断持续高负载或跨网络效果。'),
        ('D3', '输入与切分', '核对五份来源、七段边界和 13 / 26 维输入，沿用源文件时间和分段预热规则。'),
        ('D4', '模型配置', '参数尚未冻结。模型接口暂不支持 H15 自编码器和 492 参数容量对照。'),
        ('D5', '真实执行', '先核对来源和执行预算，再明确读取、拟合、评分和校准范围。拟先验证孤立森林。'),
        ('D6', '采用与迁移', '主数据采用与生产契约迁移需分别决定。保留原报告和 UGR16 的审计记录。'),
    )
    return _table('decisions', '试点准入的六项待决事项', ('事项', '状态', '还需确认什么'),
                  [(f'{key} {label}', [statuses[design['decisions'][key]], note]) for key, label, note in rows])


def render() -> str:
    """Review the fixed proposal and history supply without dataset or model I/O."""
    report = load_supply()
    if (report['schema'] != 'G13U_AGGREGATE_SUPPLY_V1' or report['gate'] != 'BLOCKED'
            or report['formal_experiments'] != 'NOT_RUN' or report['model_common_valid_minutes'] is not None):
        raise ValueError('UNSUPPORTED_GATE_REPORT')
    design = _review(report)
    occupancy = _occupancy_view(report, design)
    lineage = _lineage_view(report, design)
    from tools.data_audit import gate_cross

    prior = _history_view(report, design)
    cross = _reviewed_aggregate(gate_cross, report, design,
                                'G13U_JOINT_MINUTES_V1', 'TWO_PUBLISHED_AGGREGATES_LOCAL_CONSTRAINTS')
    history = cross['view']
    pu, pb = history['P_U'], history['P_B']
    extra_high = cross['high']['friday']
    eligible_zero, limits = _zero_bounds(report, design, cross['report_sha256'])
    added = limits['friday']
    shared_min, shared_max = limits['test_common']
    lost_min, lost_max = limits['eligible_in_invalid']
    attack_min, unknown_max = cross['pu_pairs'][0]
    attack_max, unknown_min = cross['pu_pairs'][-1]
    if (cross['author_clock_assumed'] is not False or cross['history_used_to_restrict_test'] is not False
            or cross['attack_occupied'] is not None or cross['unknown_occupied'] is not None
            or any(history[k]['affected'] != prior[k]['affected'] for k in _POLICIES)
            or pu['near'][0] != pu['near'][1] or pu['far_only'][0] != pu['far_only'][1]):
        raise ValueError('INCONSISTENT_GATE_CROSS')
    h15, h30 = occupancy['past_15'], occupancy['past_30']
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
    style = _stylesheet() + _GATE_STYLE
    digest = base64.b64encode(sha256(style.encode()).digest()).decode('ascii')
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Data Gate · G13U 试点准入与分钟供应</title>
<style>{style}</style>
</head>
<body>
<main>
  <header>
    <div class="mast"><b>DATA GATE　/　S2</b><span>CICIDS2017 improved　·　G13U</span></div>
    <div class="headline"><h1>真实试点还缺什么？</h1><strong class="status">BLOCKED</strong></div>
    <p>标签口径与主数据尚未选定，真实执行尚未批准。现有审计只能核对输入和标签供应，误报率与漏报率不可计算。</p>
    <dl class="population">
      <div><dt>四段历史共同有效</dt><dd>{sum(s['h30'] for s in design['segments']):,}</dd></div>
      <div><dt>测试段历史共同有效</dt><dd>{test['common']:,}</dd></div>
      <div><dt>P_U 标签可判定</dt><dd>{test['normal'] + test['attack']:,}</dd></div>
      <div><dt>模型共同有效</dt><dd class="pending">尚未运行</dd></div>
    </dl>
    <p>以上按分钟计。测试段按 P_U 划分，有 <b>{test['normal']:,} 分钟正常候选</b>、<b>{test['attack']:,} 分钟攻击</b>和 {test['unknown']:,} 分钟未知。模型共同有效分钟还需核对各方法的实际评分覆盖。</p>
  </header>

  <nav aria-label="本页目录">
    <ol>
      <li><a href="#admission">01 准入清单</a></li>
      <li><a href="#supply">02 分钟供应</a></li>
      <li><a href="#policies">03 标签口径</a></li>
      <li><a href="#load">04 高组样本</a></li>
      <li><a href="#protocol">05 未解析记录</a></li>
      <li><a href="#sources">06 分日来源</a></li>
      <li><a href="#history">07 历史标签</a></li>
    </ol>
  </nav>

  <section>
    <h2 id="admission" tabindex="-1"><span>01</span>试点准入清单</h2>
    {_decisions(design)}
    <p class="note">本页核对已登记的证据和试点草案。来源与模型执行未认证，页面不授予执行权限。</p>
  </section>

  <section class="supply">
    <h2 id="supply" tabindex="-1"><span>02</span>四个阶段各有多少可用分钟？</h2>
    <div class="split">
      <div>
        {_stage_table(stages)}
        {_validation_block(stages['validation'])}
      </div>
      <div class="notes">
        <p><b>共同有效</b>　当前输入和此前 15 分钟连续有效即满足 H15。此前 30 分钟也连续有效，才计入共同有效分钟。遇到分段或缺口，重新累计历史。</p>
        <p><b>训练与独立校准</b>　当前分钟和此前 30 分钟都须为正常候选。</p>
        <p><b>验证</b>　在共同有效分钟中，发布包按当前标签计数，试点草案要求当前及此前 30 分钟均正常。验证段没有可评价的攻击分钟，无法比较攻击检出效果。</p>
        <p><b>测试段只看当前标签</b>　历史输入仍须连续有效，保留过去的攻击和未知分钟。这里统计源记录供应，未经过模型预处理。</p>
      </div>
    </div>
  </section>

  <section>
    <h2 id="policies" tabindex="-1"><span>03</span>如何处理 Attempted 记录？</h2>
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
    <h2 id="load" tabindex="-1"><span>04</span>能据此判断持续高负载吗？</h2>
    <div class="split">
      <div>
        <p>训练段正常候选的每分钟完成记录数，第 90 百分位为 <b>{high['threshold']:,.1f}</b> 条。测试段正常候选须严格超过这个数才进入高组。</p>
        {_high_table(policies)}
        <p class="note">“含未解析”指高组中至少出现一条未解析记录的分钟数。最长片段只有 {high['longest_run']} 分钟，无法代表持续业务高负载。</p>
        <p>P_B 比 P_U 多出的 {extra_high['added_high']} 个高组分钟都在周五。它们合计至少 {extra_high['rows_min']:,} 条记录，其中至少 {extra_high['benign_min']:,} 条标为 BENIGN。</p>
        <p>按分时统计推算，其中至少 {added['nonzero_benign_min']:,} 条同时满足协议字段非 0、标签为 BENIGN。至少 {added['strict_majority_minutes_min']} 个分钟里，这类记录占一半以上。仅凭标签无法确认业务是否正常。</p>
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

  <section>
    <h2 id="protocol" tabindex="-1"><span>05</span>历史窗口能避开未解析记录吗？</h2>
    <div class="split">
      <div>
        <p>一分钟内只要有一条记录的源协议字段为 0，就记作“含 0”。共同有效的测试分钟中，含 0 的比例为 <b>{_ratio(occupancy['test_occupied'], occupancy['test_common'])}</b>。</p>
        <p>这 {occupancy['test_occupied']} 个分钟内合计有 {shared_min:,}–{shared_max:,} 条协议 0 记录。七段共有 {eligible_zero:,} 条逐行合格的协议 0 记录，其中 {lost_min}–{lost_max} 条落在无效分钟。两处都是计数约束给出的范围。</p>
        {_occupancy_table(occupancy)}
        <p class="note">前两项分别以高组和普通组为分母。最后一列的分母只包括高组中当前无 0 的分钟，分子只计其中此前 30 分钟内出现过 0 的分钟。</p>
      </div>
      <div class="notes">
        <p><b>历史不含当前分钟</b>　逐一检查共同有效的测试分钟，此前 15 分钟中有 {h15[0]}–{h15[1]} 分钟含 0，此前 30 分钟中有 {h30[0]}–{h30[1]} 分钟含 0。</p>
        <p><b>当前含 0 的分钟</b>　按相同口径逐日对齐两次审计的有效区间后，P_U 有 {attack_min}–{attack_max} 个攻击分钟、{unknown_min}–{unknown_max} 个未知分钟含 0。两项合计 {attack_min+unknown_max}，例如 {attack_min} 和 {unknown_max} 配对。具体值仍未知。</p>
        <p>0 是源文件中的编码，实际协议尚未确认。计数说的是记录同处一分钟，无法认定含 0 的那条记录就是攻击来源。</p>
        <p>这些测试窗口的历史中都出现过此类记录。缺少完全不含它的对照，不能判断它对误报或漏报的影响。</p>
      </div>
    </div>
    {_direction_note(report, design, occupancy['test_occupied'])}
  </section>

  <section>
    <h2 id="sources" tabindex="-1"><span>06</span>五天的来源记录如何对应到可用分钟？</h2>
    <p>名义完成时刻等于开始时刻加流时长，用于离线按分钟归桶。按所查实现，它对应最后处理的包。若包乱序，这个包的时间可能早于此前的包。</p>
    <p>按源文件日期核对原始记录，再按名义完成时刻判断记录是否落在登记区间内。前五项按条计，最后一项按分钟计。周一合并训练、验证和校准的计数，各段分别预热。</p>
    {_lineage_table(lineage)}
    <p class="note">从原始记录数中减去区间外记录数，得到区间内完成的记录数。再扣除开始时刻早于本段的跨界记录，得到逐行合格数。</p>
    <p class="note">逐行合格不保证整分钟有效。同一分钟内有跨界记录，整个分钟桶都无效。最后一列还要求连续历史有效。分日总数相符不能证明记录逐行对应，也不能据此确认实际导出时刻或采集完整性。</p>
    {_timing_note(report, design)}
    {_witness_note(report, design)}
  </section>

  <section>
    <h2 id="history" tabindex="-1"><span>07</span>当前正常的测试分钟，过去 30 分钟也都正常吗？</h2>
    <div class="split">
      <div>
        <p>只看同时满足 H15 和 H30 的测试分钟。按 P_U，当前正常的 {pu['current']:,} 分钟中，有 <b>{pu['affected']:,} 分钟</b>的历史含有攻击或未知标签。</p>
        {_history_table(history)}
        <p class="note">最后两行细分“历史含攻击或未知”。两个时段都有时只计入前 1–15 分钟。每个当前分钟只计一次。</p>
      </div>
      <div class="notes">
        <p><b>能确定哪些数</b>　结合连续正常分钟数和政策间的包含关系，再核对预热期含 0 的分钟数，P_U 的两组计数可以确定为 {pu['near'][0]} + {pu['far_only'][1]} = {pu['affected']}。</p>
        <p><b>如何读区间</b>　P_B 仍有多种可能。一行的下限与另一行的上限配对。例如 {pb['near'][0]} + {pb['far_only'][1]} = {pb['affected']}，或 {pb['near'][1]} + {pb['far_only'][0]} = {pb['affected']}。这是计数范围，不能作为置信区间。</p>
        <p><b>保留历史</b>　历史标签只用于说明样本构成。评价仍按当前标签判断，不缩减测试分母，也不能据此解释误报。</p>
      </div>
    </div>
    {_alignment_note(report, design)}
    {_high_history_note(report, design)}
  </section>

  <footer>
    <b>仅离线审计　·　正式实验 NOT_RUN</b>
    <p>范围限于作者发布的源记录。2017 年 7 月 3 日用于训练、验证和校准，4 至 7 日分日测试。
    时间按源文件解释，开始时刻加持续时间仅近似完成时刻，实际导出延迟、采集完整性及精确生成版本仍待核实。</p>
    <p>复算日期 2026-10-28　·　证据 2026-10-24-c17-g13u-audit.json<br>
    聚合 JSON 的 SHA-256（LF） <code>{escape(report['source_sha256'])}</code></p>
    <p>试点草案 {escape(design['status'])}　·　2026-12-21-pilot-design.json<br>
    草案内容的 SHA-256（不含摘要字段） <code>{escape(design['design_sha256'])}</code></p>
    <p>两次审计的交叉核算　·　2026-12-21-joint-minute-counts.json<br>
    结果内容的 SHA-256（不含摘要字段） <code>{escape(cross['report_sha256'])}</code></p>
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
    except (ValueError, OSError, KeyError, TypeError, IndexError, AttributeError, ImportError,
            RuntimeError, ArithmeticError):
        print('GATE_VIEW_UNAVAILABLE', file=sys.stderr)
        return 2
    print('GATE_VIEW_CREATED')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
