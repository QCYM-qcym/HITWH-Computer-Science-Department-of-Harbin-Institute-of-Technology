import type { SeriesPoint } from '../types'
import { reasonName } from './format'

export const chartColors = { flow: '#9ce9ce', score: '#9eb8ed', threshold: '#a5b4aa', alarm: '#ffba68' }
export type ChartSource = 'demo' | 'synthetic' | 'task'
const sourceName: Record<ChartSource, string> = { demo: '独立合成示意 · 非任务结果', synthetic: '合成任务 · 当前页', task: '当前任务 · 当前页' }
export const exactScore = (value: number | null | undefined) => value == null || !Number.isFinite(value) ? '未提供' : String(value)
export function minuteReading(point: SeriesPoint | undefined, timestamp: number | undefined, source: ChartSource) {
  const time = timestamp !== undefined && Number.isFinite(new Date(timestamp).getTime()) ? new Date(timestamp).toISOString().slice(0, 16).replace('T', ' ') + ' UTC' : '时间未提供'
  const flow = point?.flow_count == null || !Number.isFinite(point.flow_count) ? '未提供' : exactScore(point.flow_count) + ' 条'
  const alarm = !point ? '未提供' : !point.valid ? '不可评分' : point.alarm === null ? '未提供' : point.alarm ? '已报警' : '未报警'
  return { time, source: sourceName[source], flow, score: exactScore(point?.valid ? point.score : null), threshold: exactScore(point?.valid ? point.threshold : null), alarm,
    reason: !point ? '该分钟无记录' : !point.valid ? reasonName[point.invalid_reason ?? ''] ?? '未提供不可评分原因' : '', alarmed: !!point?.valid && point.alarm === true }
}
export function tooltipTime(params: unknown): number | undefined {
  const entries = Array.isArray(params) ? params : [params]
  for (const entry of entries) {
    if (!entry || typeof entry !== 'object') continue
    const value = entry as { axisValue?: unknown; value?: unknown }
    const time = value.axisValue ?? (Array.isArray(value.value) ? value.value[0] : undefined)
    const parsed = typeof time === 'number' ? time : typeof time === 'string' ? Date.parse(time) : NaN
    if (Number.isFinite(parsed)) return parsed
  }
}
export function chartDateRange(points: SeriesPoint[]) {
  const days = points.map(point => Date.parse(point.timestamp)).filter(Number.isFinite)
  if (!days.length) return 'UTC · 无时间记录'
  const first = new Date(Math.min(...days)).toISOString().slice(0, 10), last = new Date(Math.max(...days)).toISOString().slice(0, 10)
  return `UTC · ${first}${first === last ? '' : ` — ${last}`}`
}
export function timeAxisLabel(points: SeriesPoint[], demo = false) {
  const multipleDays = new Set(points.map(point => point.timestamp.slice(0, 10))).size > 1
  return (value: number) => {
    if (!Number.isFinite(new Date(value).getTime())) return ''
    if (demo && value === Date.UTC(2026, 0, 2)) return '24:00'
    const date = new Date(value).toISOString()
    return `${multipleDays ? date.slice(5, 10) + '\n' : ''}${date.slice(11, 16)}`
  }
}
export function minuteTooltip(points: SeriesPoint[], source: ChartSource, runId?: string) {
  const byTime = new Map(points.map(point => [Date.parse(point.timestamp), point]))
  let lastTimestamp: number | undefined, lastNode: HTMLDivElement | undefined
  return (params: unknown) => {
    const timestamp = tooltipTime(params), point = timestamp === undefined ? undefined : byTime.get(timestamp)
    if (lastNode && timestamp === lastTimestamp) return lastNode
    const reading = minuteReading(point, timestamp, source)
    // ECharts accepts a DOM node. Never interpolate HTML or rich-text templates.
    const node = document.createElement('div'); node.className = 'minute-tooltip'; node.setAttribute('role', 'tooltip')
    const text = (className: string, value: string) => { const element = document.createElement('div'); element.className = className; element.textContent = value; return element }
    const context = text('minute-tooltip-source', runId && source !== 'demo' ? `${source === 'synthetic' ? '合成任务' : '任务'} · ${runId}` : reading.source)
    context.title = context.textContent ?? ''
    node.append(text('minute-tooltip-time', reading.time), context)
    for (const [key, label, value] of [['flow', '流记录数', reading.flow], ['score', '异常分数', reading.score], ['threshold', '阈值', reading.threshold], ['alarm', '报警判断', reading.reason ? `${reading.alarm} · ${reading.reason}` : reading.alarm]] as const) {
      if (source === 'demo' && (key === 'score' || key === 'threshold')) continue
      const row = document.createElement('div'); row.className = 'minute-tooltip-row'
      const dot = document.createElement('i'); dot.style.backgroundColor = chartColors[key]; dot.dataset.tooltipKey = key; dot.setAttribute('aria-hidden', 'true')
      const output = text('minute-tooltip-value', value)
      if (key === 'alarm' && reading.alarmed) output.style.color = chartColors.alarm
      row.append(dot, text('minute-tooltip-label', label), output); node.append(row)
    }
    lastTimestamp = timestamp; lastNode = node
    return node
  }
}
export const minuteTooltipStyle = {
  trigger: 'axis' as const, triggerOn: 'mousemove|click', confine: true, renderMode: 'html' as const,
  // Hidden hosts leave layout; visible tips use the current viewport without stale-position tweening.
  transitionDuration: 0,
  backgroundColor: '#121b1d', borderColor: '#3d5350', borderWidth: 1, borderRadius: 7, padding: [8, 10],
  axisPointer: { type: 'line' as const, lineStyle: { color: '#9cbdb3', type: 'dashed' as const, width: 1 } },
  textStyle: { color: '#e9eeee', fontSize: 12 },
}
