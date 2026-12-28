import { mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as echarts from 'echarts/core'
import OverviewTrend from '../components/OverviewTrend.vue'
import ReplayChart from '../components/ReplayChart.vue'
import type { SeriesPoint } from '../types'
const point = (timestamp: string, flow_count: number | null, score: number | null, threshold: number | null, alarm: boolean | null, valid = true): SeriesPoint => ({ timestamp, flow_count, score, threshold, alarm, valid, invalid_reason: valid ? null : 'warmup' })
const A = [point('2026-02-01T23:59:00Z', 0, 0, 1, false), point('2026-02-02T00:00:00Z', 10, 1, 1, false), point('2026-02-02T00:02:00Z', null, 2, 1, true), point('2026-02-02T00:03:00Z', 20, null, null, null, false)]
let view: VueWrapper | undefined
beforeEach(() => {
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(1000)
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(340)
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({ measureText: (text: string) => ({ width: text.length * 7 }) } as unknown as CanvasRenderingContext2D)
})
afterEach(() => { view?.unmount(); view = undefined; vi.restoreAllMocks(); document.body.innerHTML = '' })
describe('independent chart fidelity counterexamples', () => {
  it('disambiguates repeated clock times by UTC date and identifies the current task next to the chart', () => {
    const points = [point('2026-02-04T12:00:00Z', 10, 2, 1, true), point('2026-02-04T12:01:00Z', 10, 1, 1, false), point('2026-02-05T12:00:00Z', 10, 2, 1, true), point('2026-02-05T12:01:00Z', 10, 1, 1, false)]
    view = mount(OverviewTrend, { props: { points, demo: false, runId: 'charts-C' }, attachTo: document.body })
    const chart = echarts.getInstanceByDom(view.get('.overview-chart').element as HTMLElement)!
    const option = chart.getOption() as { xAxis: { axisLabel: { formatter: (value: number) => string } }[] }
    const format = option.xAxis[0]!.axisLabel.formatter
    expect(format(Date.parse(points[0]!.timestamp))).toContain('02-04')
    expect(format(Date.parse(points[2]!.timestamp))).toContain('02-05')
    expect(view.text()).toContain('2026-02-04 — 2026-02-05')
    expect(view.text()).toContain('charts-C')
  })
  it('preserves the same-page zoom window and legend selection when only density changes', async () => {
    view = mount(ReplayChart, { props: { points: A, budget: 300, runId: 'charts-A' }, attachTo: document.body })
    const chart = echarts.getInstanceByDom(view.get('.replay-chart').element as HTMLElement)!
    chart.dispatchAction({ type: 'dataZoom', start: 25, end: 75 })
    chart.dispatchAction({ type: 'legendUnSelect', name: '阈值' })
    await view.setProps({ budget: 1000 })
    const option = chart.getOption() as { dataZoom: { start: number; end: number }[]; legend: { selected: Record<string, boolean> }[] }
    expect(option.dataZoom.map(zoom => [zoom.start, zoom.end])).toEqual([[25, 75], [25, 75]])
    expect(option.legend[0]!.selected['阈值']).toBe(false)
  })
  it('preserves non-alarm extrema and discloses sampling in the standard analysis density', async () => {
    const points = Array.from({ length: 501 }, (_, index) => point(new Date(Date.UTC(2026, 1, 3, 0, index)).toISOString(), index === 1 ? 1000 : 0, index === 3 ? 0.75 : 0, 1, false))
    view = mount(ReplayChart, { props: { points, budget: 300, runId: 'charts-B' }, attachTo: document.body })
    const chart = echarts.getInstanceByDom(view.get('.replay-chart').element as HTMLElement)!
    const series = chart.getOption().series as { data: [string, number | null][] }[]
    expect(series[0]!.data).toContainEqual([points[1]!.timestamp, 1000])
    expect(series[1]!.data).toContainEqual([points[3]!.timestamp, 0.75])
    await view.vm.$nextTick()
    expect(view.text()).toContain('抽样保留极值')
  })
  it('retains the non-alarm spike at minute one on a 501-record task page', () => {
    const points = Array.from({ length: 501 }, (_, index) => point(new Date(Date.UTC(2026, 1, 3, 0, index)).toISOString(), index === 1 ? 1000 : 0, 0, 1, false))
    const before = JSON.stringify(points)
    view = mount(OverviewTrend, { props: { points, demo: false, runId: 'charts-B' }, attachTo: document.body })
    const chart = echarts.getInstanceByDom(view.get('.overview-chart').element as HTMLElement)!
    const series = chart.getOption().series as { data: [string, number | null][] }[]
    expect(series[0]!.data).toHaveLength(501)
    expect(series[0]!.data).toContainEqual([points[1]!.timestamp, 1000])
    expect(JSON.stringify(points)).toBe(before)
  })
  it('discloses an alarm with unknown flow and opens its raw minute without fabricating a zero marker', async () => {
    const before = JSON.stringify(A)
    view = mount(OverviewTrend, { props: { points: A, demo: false, runId: 'charts-A' }, attachTo: document.body })
    const notice = view.findAll('button').find(button => button.text().includes('流记录数未知'))
    expect(notice).toBeDefined()
    expect(notice!.text()).toContain('1 个报警分钟')
    const chart = echarts.getInstanceByDom(view.get('.overview-chart').element as HTMLElement)!
    const series = chart.getOption().series as { data: unknown[] }[]
    expect(series[1]!.data).toEqual([])
    expect(series[0]!.data).toContainEqual([A[2]!.timestamp, null])
    await notice!.trigger('click')
    expect(view.get('[aria-label="逐分钟预览读数"]').text()).toContain('00:02 UTC')
    expect(view.get('[aria-label="逐分钟预览读数"]').findAll('dd').map(value => value.text())).toEqual(['未提供', '2', '1', '已报警'])
    expect(view.emitted('select')).toBeUndefined()
    const open = view.findAll('button').find(button => button.text() === '打开此分钟详情 ↗')!
    await open.trigger('click')
    expect(view.emitted('select')).toEqual([[A[2]!.timestamp, 'charts-A']])
    expect(JSON.stringify(A)).toBe(before)
  })
})
