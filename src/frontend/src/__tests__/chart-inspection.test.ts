import { createPinia } from 'pinia'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as echarts from 'echarts/core'
import App from '../App.vue'
import ReplayChart from '../components/ReplayChart.vue'
import AnalysisView from '../views/AnalysisView.vue'
import LazyPanel from '../components/LazyPanel.vue'
import { createMockApi } from '../api/mock'
import { useWorkspaceStore } from '../stores/workspace'

let view: VueWrapper | undefined
beforeEach(() => {
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(1000)
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(340)
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({ measureText: (text: string) => ({ width: text.length * 7 }) } as unknown as CanvasRenderingContext2D)
})
afterEach(() => { view?.unmount(); view = undefined; vi.restoreAllMocks(); document.body.innerHTML = '' })
const settle = async () => { await vi.dynamicImportSettled(); await flushPromises() }

describe('chart inspection and task detail boundary', () => {
  it.each(['data', 'tasks', 'comparison'] as const)('does not forward analysis focus attributes into the %s view or emit Vue warnings', async page => {
    // Spy records without replacing the original console implementation.
    const warning = vi.spyOn(console, 'warn')
    const pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(createMockApi())
    view = mount(App, { global: { plugins: [pinia], stubs: { GlobeScene: true } }, attachTo: document.body })
    await settle(); await view.get(`[data-nav="${page}"]`).trigger('click'); await settle()
    expect(warning).not.toHaveBeenCalled()
    const forwarded = view.findComponent(LazyPanel).vm.$attrs
    expect(forwarded).not.toHaveProperty('focus-timestamp')
    expect(forwarded).not.toHaveProperty('focus-run-id')
    expect(forwarded).not.toHaveProperty('focusTimestamp')
    expect(forwarded).not.toHaveProperty('focusRunId')
  })
  it('rejects a previous task focus intent when the analysis module mounts after the task has changed', async () => {
    const api = createMockApi(), minute = vi.spyOn(api, 'minute')
    const pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(api)
    await store.openExample()
    view = mount(AnalysisView, { props: { focusTimestamp: '2026-01-01T00:02:00Z', focusRunId: 'previous-task-A' }, global: { plugins: [pinia] }, attachTo: document.body })
    await settle()
    expect(minute).not.toHaveBeenCalled()
    expect(store.minute).toBeNull()
    expect(view.text()).toContain('任务已切换')
  })
  it('keeps a near-threshold score distinguishable from its threshold in minute details', async () => {
    const api = createMockApi(), original = api.minute
    api.minute = async (...args) => { const detail = await original(...args); return { ...detail, point: { ...detail.point, score: 1.0000000000000002 } } }
    const pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(api)
    view = mount(App, { global: { plugins: [pinia], stubs: { GlobeScene: true } }, attachTo: document.body })
    await settle(); await store.openExample(); await store.selectMinute('2026-01-01T00:02:00Z')
    await view.get('[data-nav="analysis"]').trigger('click'); await settle()
    const values = view.get('.minute-summary').findAll('dd').map(value => value.text())
    expect(values).toEqual(['报警', '1.0000000000000002', '1', '30'])
    expect(store.minute?.point.alarm).toBe(true)
  })
  it('opens the unknown-flow alarm minute from overview only after its explicit detail action', async () => {
    const api = createMockApi(), series = api.series, alarms = api.alarms, minute = api.minute
    const omitFlow = <T extends { items: { timestamp: string; flow_count: number | null }[] }>(page: T): T => ({ ...page, items: page.items.map(point => point.timestamp.endsWith('00:02:00Z') ? { ...point, flow_count: null } : point) })
    api.series = async (...args) => omitFlow(await series(...args)); api.alarms = async (...args) => omitFlow(await alarms(...args))
    api.minute = vi.fn(async (...args: Parameters<typeof minute>) => { const detail = await minute(...args); return { ...detail, point: { ...detail.point, flow_count: null } } })
    const pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(api)
    view = mount(App, { global: { plugins: [pinia], stubs: { GlobeScene: true } }, attachTo: document.body })
    await settle(); await store.openExample(); await settle()
    const notice = view.findAll('button').find(button => button.text().includes('流记录数未知'))!
    await notice.trigger('click'); await settle()
    expect(api.minute).not.toHaveBeenCalled()
    const open = view.findAll('button').find(button => button.text() === '打开此分钟详情 ↗')
    expect(open).toBeDefined()
    await open!.trigger('click'); await settle(); await settle()
    expect(view.get('h1').text()).toBe('异常分析')
    expect(api.minute).toHaveBeenCalledTimes(1)
    expect(store.minute?.point).toMatchObject({ timestamp: '2026-01-01T00:02:00Z', flow_count: null, score: 1.5, alarm: true })
    expect(document.activeElement?.getAttribute('aria-label')).toBe('所选分钟详情')
  })
  it('keeps hover, tap and keyboard preview local until the user explicitly opens a minute', async () => {
    const api = createMockApi(), calls = Object.fromEntries((['datasets', 'submit', 'status', 'series', 'alarms', 'evaluation', 'minute', 'download'] as const).map(name => [name, vi.spyOn(api, name)]))
    const pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(api)
    view = mount(App, { global: { plugins: [pinia], stubs: { GlobeScene: true } }, attachTo: document.body })
    await settle(); await store.openExample(); await store.selectMinute('2026-01-01T00:00:00Z')
    await view.get('[data-nav="analysis"]').trigger('click'); await settle()
    const beforeCalls = Object.fromEntries(Object.entries(calls).map(([name, spy]) => [name, spy.mock.calls.length]))
    const beforeMinute = JSON.stringify(store.minute), beforeEvaluation = JSON.stringify(store.evaluation)
    const plot = view.get('.replay-chart'), chart = echarts.getInstanceByDom(plot.element as HTMLElement)!
    chart.dispatchAction({ type: 'dataZoom', start: 10, end: 100 })
    chart.dispatchAction({ type: 'legendUnSelect', name: '阈值' })
    const beforeZoom = JSON.stringify(chart.getOption().dataZoom), beforeLegend = JSON.stringify(chart.getOption().legend)
    chart.dispatchAction({ type: 'showTip', seriesIndex: 3, dataIndex: 0 })
    chart.trigger('click', { type: 'click', componentType: 'series', componentSubType: 'scatter', componentIndex: 3, seriesType: 'scatter', seriesIndex: 3, seriesName: '报警', name: '2026-01-01T00:02:00Z', dataIndex: 0, data: ['2026-01-01T00:02:00Z', 1.5], value: ['2026-01-01T00:02:00Z', 1.5], $vars: ['seriesName', 'name', 'value'] })
    await plot.trigger('keydown', { key: 'End' }); await plot.trigger('keydown', { key: 'ArrowLeft' }); await settle()
    expect(Object.fromEntries(Object.entries(calls).map(([name, spy]) => [name, spy.mock.calls.length]))).toEqual(beforeCalls)
    expect(JSON.stringify(store.minute)).toBe(beforeMinute)
    expect(JSON.stringify(store.evaluation)).toBe(beforeEvaluation)
    expect(JSON.stringify(chart.getOption().dataZoom)).toBe(beforeZoom)
    expect(JSON.stringify(chart.getOption().legend)).toBe(beforeLegend)
    expect(view.get('[aria-label="逐分钟预览读数"]').text()).toContain('合成任务 · 当前页')
    expect(view.get('[aria-label="逐分钟预览读数"]').text()).toContain('2026-01-01 00:02 UTC')
    const open = view.findAll('button').find(button => button.text() === '打开此分钟详情 ↗')!
    await open.trigger('click'); await settle()
    expect(calls.minute!.mock.calls.length).toBe(beforeCalls.minute! + 1)
    expect(store.minute?.point.timestamp).toBe('2026-01-01T00:02:00Z')
    expect(JSON.stringify(store.evaluation)).toBe(beforeEvaluation)
  })
  it('removes an active tooltip and disposes its chart when the analysis view unmounts', async () => {
    const points = (await createMockApi().series('synthetic-succeeded', {})).items
    view = mount(ReplayChart, { props: { points, budget: 300 }, attachTo: document.body })
    const chart = echarts.getInstanceByDom(view.get('.replay-chart').element as HTMLElement)!
    chart.dispatchAction({ type: 'showTip', seriesIndex: 3, dataIndex: 0 })
    await vi.waitFor(() => expect(document.querySelector('[role="tooltip"]')).not.toBeNull(), { timeout: 500 })
    view.unmount(); view = undefined
    expect(chart.isDisposed()).toBe(true)
    expect(document.querySelector('[role="tooltip"]')).toBeNull()
  })
})
