import { mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as echarts from 'echarts/core'
import OverviewTrend from '../components/OverviewTrend.vue'
import ReplayChart from '../components/ReplayChart.vue'
import { demoDay } from '../components/overview'
import { createMockApi } from '../api/mock'
import { chartColors, minuteTooltip } from '../components/chart-tooltip'
import type { SeriesPoint } from '../types'

let view: VueWrapper | undefined
const tooltipText = (view: VueWrapper) => view.find('[role="tooltip"]').exists() ? view.get('[role="tooltip"]').text() : view.findAll('svg text').map(text => text.text()).join(' ')
beforeEach(() => {
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(1000)
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(340)
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({ measureText: (text: string) => ({ width: text.length * 7 }) } as unknown as CanvasRenderingContext2D)
})
afterEach(() => { view?.unmount(); view = undefined; vi.restoreAllMocks(); document.body.innerHTML = '' })

describe('minute tooltip meaning', () => {
  it.each(['overview', 'replay'] as const)('removes the hidden %s tooltip host from layout and can show the next raw reading again', async kind => {
    const points = (await createMockApi().series('synthetic-succeeded', {})).items
    view = kind === 'overview'
      ? mount(OverviewTrend, { props: { points, demo: false, synthetic: true, runId: 'synthetic-succeeded' }, attachTo: document.body })
      : mount(ReplayChart, { props: { points, budget: 300, synthetic: true, runId: 'synthetic-succeeded' }, attachTo: document.body })
    const chart = view.get('[data-minute-chart]')
    await chart.trigger('keydown', { key: 'End' })
    await vi.waitFor(() => expect(view!.find('[role="tooltip"]').exists()).toBe(true))
    const host = view.get('[role="tooltip"]').element.parentElement!
    expect(host.style.display).toBe('block')
    expect(view.get('[role="tooltip"]').text()).toContain('2026-01-01 00:03 UTC')
    await chart.trigger('keydown', { key: 'Escape' })
    await vi.waitFor(() => expect(host.style.display).toBe('none'), { timeout: 500 })
    expect(view.get('details').attributes('open')).toBeUndefined()
    await chart.trigger('keydown', { key: 'ArrowLeft' })
    await vi.waitFor(() => expect(host.style.display).toBe('block'))
    expect(view.get('[role="tooltip"]').text()).toContain('2026-01-01 00:02 UTC')
    expect(view.get('[role="tooltip"]').text()).toContain('30 条')
    expect(view.get('[role="tooltip"]').text()).toContain('已报警')
    expect(view.emitted('select')).toBeUndefined()
  })
  it('keeps overview UTC context and sampling in the native preview summary without changing raw keyboard readings', async () => {
    const points = (await createMockApi().series('synthetic-succeeded', {})).items
    view = mount(OverviewTrend, { props: { points, demo: false, synthetic: true, runId: 'synthetic-succeeded' }, attachTo: document.body })
    const summary = view.get('summary')
    expect(summary.text()).toContain('UTC')
    expect(summary.text()).toContain('synthetic-succeeded')
    expect(summary.text()).toContain('逐分钟预览')
    expect(view.get('.chart-context').element.closest('summary')).toBe(summary.element)
    expect(view.get('details').attributes('open')).toBeUndefined()
    await view.get('.overview-chart').trigger('keydown', { key: 'End' })
    expect(view.get('details').attributes('open')).toBeDefined()
    expect(view.get('[aria-label="逐分钟预览读数"]').text()).toContain('2026-01-01 00:03 UTC')
    expect(view.emitted('select')).toBeUndefined()
  })
  it('keeps the analysis context outside the compact overview summary', async () => {
    const points = (await createMockApi().series('synthetic-succeeded', {})).items
    view = mount(ReplayChart, { props: { points, budget: 300, runId: 'synthetic-succeeded' }, attachTo: document.body })
    expect(view.get('.chart-context').element.closest('summary')).toBeNull()
    expect(view.get('summary').text()).toContain('仅查看，不改变详情')
  })
  it('leaves browser navigation shortcuts such as Control+Home unconsumed', async () => {
    const points = (await createMockApi().series('synthetic-succeeded', {})).items
    view = mount(ReplayChart, { props: { points, budget: 300 }, attachTo: document.body })
    const event = new KeyboardEvent('keydown', { key: 'Home', ctrlKey: true, bubbles: true, cancelable: true })
    view.get('.replay-chart').element.dispatchEvent(event); await view.vm.$nextTick()
    expect(event.defaultPrevented).toBe(false)
    expect(view.get('details').attributes('open')).toBeUndefined()
    expect(view.emitted('select')).toBeUndefined()
  })
  it('keeps real zero, missing alarm and invalid-minute semantics separate in visible tooltip text', async () => {
    const base = (await createMockApi().series('synthetic-succeeded', {})).items[1]!
    for (const [point, expected] of [
      [{ ...base, flow_count: 0, score: 0, threshold: 0, alarm: false }, '未报警'],
      [{ ...base, flow_count: 0, score: 0, threshold: 0, alarm: null }, '未提供'],
      [{ ...base, flow_count: 0, valid: false, score: null, threshold: null, alarm: null, invalid_reason: 'warmup' }, '不可评分'],
    ] as [SeriesPoint, string][]) {
      view = mount(ReplayChart, { props: { points: [point], budget: 300 }, attachTo: document.body })
      const chart = echarts.getInstanceByDom(view.get('.replay-chart').element as HTMLElement)!
      chart.dispatchAction({ type: 'showTip', seriesIndex: 0, dataIndex: 0 })
      await vi.waitFor(() => expect(tooltipText(view!)).toContain('0 条'), { timeout: 500 })
      const text = tooltipText(view)
      expect(text).toContain(expected)
      if (!point.valid || point.alarm === null) expect(text).not.toContain('未报警')
      expect(view.emitted('select')).toBeUndefined()
      view.unmount(); view = undefined
    }
  })
  it('uses the actual mint series color for both the overview line and tooltip key', () => {
    view = mount(OverviewTrend, { props: { points: [demoDay[720]!], demo: true }, attachTo: document.body })
    const chart = echarts.getInstanceByDom(view.get('.overview-chart').element as HTMLElement)!
    const option = chart.getOption() as { series: { itemStyle: { color: string }; lineStyle: { color: string } }[] }
    expect(option.series[0]!.itemStyle.color).toBe(chartColors.flow)
    expect(option.series[0]!.lineStyle.color).toBe(chartColors.flow)
  })
  it('actually renders the mint tooltip key instead of only storing an unused rich-text style', async () => {
    view = mount(OverviewTrend, { props: { points: [demoDay[720]!], demo: true }, attachTo: document.body })
    const chart = echarts.getInstanceByDom(view.get('.overview-chart').element as HTMLElement)!
    chart.dispatchAction({ type: 'showTip', seriesIndex: 1, dataIndex: 0 })
    await vi.waitFor(() => {
      const htmlKey = view!.find('[data-tooltip-key="flow"]')
      const svgKey = view!.findAll('svg text').find(node => node.text() === '●')
      const color = htmlKey.exists() ? getComputedStyle(htmlKey.element).backgroundColor : svgKey?.attributes('fill')
      expect(color).toMatch(/#9ce9ce|rgb\(156, 233, 206\)/)
    }, { timeout: 500 })
  })
  it('uses fixed labels and safe date/number output rather than raw rich-text or HTML input', async () => {
    const base = (await createMockApi().series('synthetic-succeeded', {})).items[0]!
    const hostile = { ...base, invalid_reason: '{time|<img src=x onerror=alert(1)>}' } as unknown as SeriesPoint
    const node = minuteTooltip([hostile], 'synthetic')([{ axisValue: Date.parse(hostile.timestamp), value: [hostile.timestamp, '<script>'] }]); const formatted = node.textContent
    expect(formatted).toContain('未提供不可评分原因')
    expect(formatted).not.toContain('<img')
    expect(formatted).not.toContain('<script>')
    expect(node.querySelector('img,script')).toBeNull()
    expect(minuteTooltip([], 'task')({ axisValue: 1e30 }).textContent).toContain('时间未提供')
    expect(minuteTooltip([], 'task')({ axisValue: Date.parse(base.timestamp) }).textContent).toContain('该分钟无记录')
  })
  it('reads raw current-page minutes even when display sampling omits them', async () => {
    const base = (await createMockApi().series('synthetic-succeeded', {})).items[1]!
    const points = Array.from({ length: 10 }, (_, index) => ({ ...base, timestamp: new Date(Date.parse(base.timestamp) + index * 60_000).toISOString(), flow_count: 10 + index, score: 1.0000000000000002, threshold: 1, alarm: false }))
    view = mount(ReplayChart, { props: { points, budget: 2 }, attachTo: document.body })
    const chart = echarts.getInstanceByDom(view.get('.replay-chart').element as HTMLElement)!
    const before = JSON.stringify(chart.getOption().series)
    await view.get('.replay-chart').trigger('keydown', { key: 'Home' })
    await view.get('.replay-chart').trigger('keydown', { key: 'ArrowRight' })
    const preview = view.get('[aria-label="逐分钟预览读数"]')
    expect(view.get('details').attributes('open')).toBeDefined()
    expect(preview.text()).toContain('2026-01-01 00:02 UTC')
    expect(preview.text()).toContain('11 条')
    expect(preview.text()).toContain('1.0000000000000002')
    expect(JSON.stringify(chart.getOption().series)).toBe(before)
    expect(view.emitted('select')).toBeUndefined()
  })
  it('treats data clicks as preview and emits detail selection only from an explicit action', async () => {
    const points = (await createMockApi().series('synthetic-succeeded', {})).items
    view = mount(ReplayChart, { props: { points, budget: 300 }, attachTo: document.body })
    const chart = echarts.getInstanceByDom(view.get('.replay-chart').element as HTMLElement)!
    chart.trigger('click', { type: 'click', componentType: 'series', componentSubType: 'scatter', componentIndex: 3, seriesType: 'scatter', seriesIndex: 3, seriesName: '报警', name: points[2]!.timestamp, dataIndex: 0, data: [points[2]!.timestamp, 1.5], value: [points[2]!.timestamp, 1.5], $vars: ['seriesName', 'name', 'value'] })
    expect(view.emitted('select')).toBeUndefined()
    await view.get('summary').trigger('click')
    // jsdom does not implement native details toggling for synthetic click.
    const details = view.get('details'); (details.element as HTMLDetailsElement).open = true; await details.trigger('toggle')
    expect(view.get('[aria-label="逐分钟预览读数"]').text()).toContain('00:02 UTC')
    const open = view.findAll('button').find(button => button.text() === '打开此分钟详情 ↗')!
    await open.trigger('click')
    expect(view.emitted('select')).toEqual([[points[2]!.timestamp]])
  })
  it('provides the same local keyboard readout on the independent overview', async () => {
    view = mount(OverviewTrend, { props: { points: demoDay.slice(719, 721), demo: true }, attachTo: document.body })
    await view.get('.overview-chart').trigger('keydown', { key: 'End' })
    const preview = view.find('[aria-label="逐分钟预览读数"]')
    expect(preview.exists()).toBe(true)
    expect(view.get('details').attributes('open')).toBeDefined()
    expect(preview.text()).toContain('2026-01-01 12:00 UTC')
    expect(preview.text()).toContain('384 条')
    expect(preview.text()).toContain('独立合成示意')
    expect(preview.text()).toContain('已报警')
    expect(view.emitted('select')).toBeUndefined()
  })
  it('previews an all-null warmup minute by keyboard without selecting or filling zero', async () => {
    const points = (await createMockApi().series('synthetic-succeeded', {})).items
    view = mount(ReplayChart, { props: { points, budget: 300, synthetic: true }, attachTo: document.body })
    await view.get('.replay-chart').trigger('keydown', { key: 'Home' })
    const preview = view.find('[aria-label="逐分钟预览读数"]')
    expect(preview.exists()).toBe(true)
    expect(preview.text()).toContain('历史预热')
    expect(preview.text()).toContain('不可评分')
    expect(preview.text()).not.toContain('未报警')
    expect(preview.findAll('dd').map(value => value.text())).toEqual(['未提供', '未提供', '未提供', '不可评分'])
    expect(view.emitted('select')).toBeUndefined()
  })
  it('links both analysis time cursors without changing the selected minute or zoom', async () => {
    const points = (await createMockApi().series('synthetic-succeeded', {})).items
    view = mount(ReplayChart, { props: { points, budget: 300 }, attachTo: document.body })
    const chart = echarts.getInstanceByDom(view.get('.replay-chart').element as HTMLElement)!
    chart.dispatchAction({ type: 'dataZoom', start: 20, end: 100 })
    const before = JSON.stringify(chart.getOption().dataZoom)
    chart.dispatchAction({ type: 'showTip', seriesIndex: 3, dataIndex: 0 })
    await vi.waitFor(() => {
      const axes = chart.getOption().xAxis as { axisPointer: { value: number } }[]
      expect(axes.map(axis => axis.axisPointer.value)).toEqual([Date.parse(points[2]!.timestamp), Date.parse(points[2]!.timestamp)])
    }, { timeout: 500 })
    expect(view.emitted('select')).toBeUndefined()
    expect(JSON.stringify(chart.getOption().dataZoom)).toBe(before)
  })
  it('shows an alarm event separately from its score of 1.5 on the analysis chart', async () => {
    const points = (await createMockApi().series('synthetic-succeeded', {})).items
    view = mount(ReplayChart, { props: { points, budget: 300 }, attachTo: document.body })
    const chart = echarts.getInstanceByDom(view.get('.replay-chart').element as HTMLElement)!
    chart.dispatchAction({ type: 'showTip', seriesIndex: 3, dataIndex: 0 })
    await vi.waitFor(() => expect(tooltipText(view!)).toContain('已报警'), { timeout: 500 })
    const text = tooltipText(view)
    expect(text).toContain('异常分数')
    expect(text).toContain('1.5')
    expect(text).not.toMatch(/报警\s+1.5/)
    expect(view.emitted('select')).toBeUndefined()
  })
  it('describes the noon demo alarm as a boolean event rather than 384 alarms', async () => {
    const point = demoDay[720]!
    expect(point.flow_count).toBe(384)
    view = mount(OverviewTrend, { props: { points: [point], demo: true }, attachTo: document.body })
    const chart = echarts.getInstanceByDom(view.get('.overview-chart').element as HTMLElement)!
    chart.dispatchAction({ type: 'showTip', seriesIndex: 1, dataIndex: 0 })
    await vi.waitFor(() => expect(tooltipText(view!)).toContain('已报警'), { timeout: 500 })
    const text = tooltipText(view)
    expect(text).toContain('流记录数')
    expect(text).toContain('384 条')
    expect(text).toContain('UTC')
    expect(text).toContain('独立合成示意')
    expect(text).not.toMatch(/报警\s+384/)
  })
})
