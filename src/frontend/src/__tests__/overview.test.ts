import { mount, flushPromises as flushVue } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from '../App.vue'
import { useWorkspaceStore } from '../stores/workspace'
import { demoDay, pageCounts } from '../components/overview'
import { createMockApi } from '../api/mock'

async function settle() { await vi.dynamicImportSettled(); await flushVue() }

describe('overview', () => {
  afterEach(() => { vi.unstubAllEnvs(); vi.unstubAllGlobals() })
  it('keeps the synthetic day separate from the four-minute replay', async () => {
    expect(demoDay).toHaveLength(1440)
    expect(demoDay.filter(x => x.valid)).toHaveLength(1386)
    expect(demoDay.filter(x => x.alarm)).toHaveLength(12)
    expect(demoDay.every(x => !x.alarm || x.valid)).toBe(true)
    const pinia = createPinia()
    const store = useWorkspaceStore(pinia)
    const app = mount(App, { global: { plugins: [pinia] } })
    await settle()
    expect(app.get('h1').text()).toBe('流量概览')
    expect(app.get('.stats').text()).toContain('1,440')
    await app.get('[aria-label="趋势时间范围"]').setValue('6')
    expect(app.get('.stats').text()).toContain('360')
    expect(store.runs).toHaveLength(0)
    await app.get('[data-test="new-run"]').trigger('click'); await settle()
    expect(app.find('.form-grid').exists()).toBe(true)
    await store.openRun('synthetic-succeeded')
    await app.get('[data-nav="overview"]').trigger('click'); await settle()
    expect(app.get('.recent').text()).toContain('synthetic-succeeded')
    expect(app.get('.recent').text()).not.toContain('工作日流量回放')
    expect(store.series?.total).toBe(4)
    app.unmount()
  })
  it('distinguishes unknown results, an empty page and a genuine zero flow', () => {
    expect(pageCounts(null)).toEqual({ minutes: null, valid: null, alarms: null })
    expect(pageCounts([])).toEqual({ minutes: 0, valid: 0, alarms: 0 })
    const zero = { ...demoDay[60]!, flow_count: 0, alarm: false }
    expect(pageCounts([zero])).toEqual({ minutes: 1, valid: 1, alarms: 0 })
    expect(zero.flow_count).toBe(0)
  })
  it('counts the current page, labels the range total, and never recomputes evaluation', async () => {
    const api = createMockApi(), series = api.series
    api.series = async (id, query) => ({ ...await series(id, query), total: 400 })
    const pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(api)
    const app = mount(App, { global: { plugins: [pinia] } })
    await settle(); await store.openRun('synthetic-succeeded'); await settle()
    const evaluation = JSON.stringify(store.evaluation)
    expect(app.get('.stats').text()).toContain('当前页分钟4')
    expect(app.get('.stats').text()).toContain('当前页有效分钟3')
    expect(app.get('.stats').text()).toContain('当前页报警1')
    expect(app.get('.chart-caption').text()).toContain('筛选范围总数 400')
    expect(app.find('[aria-label="趋势时间范围"]').exists()).toBe(false)
    await app.get('[aria-label="展开趋势图"]').trigger('click'); await settle()
    expect(app.get('.trend-section').classes()).toContain('expanded')
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })); await settle()
    expect(app.get('.trend-section').classes()).not.toContain('expanded')
    expect(JSON.stringify(store.evaluation)).toBe(evaluation)
    app.unmount()
  })
  it('does not show the decorative day or decorative jobs in HTTP mode', async () => {
    vi.stubEnv('VITE_API_MODE', 'http')
    const pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(createMockApi())
    const app = mount(App, { global: { plugins: [pinia] } }); await settle()
    expect(app.get('.stats').text()).toContain('当前页分钟—')
    expect(app.get('.stats').text()).toContain('本会话运行任务00')
    expect(app.text()).not.toContain('1,440')
    expect(app.get('.recent').text()).not.toContain('工作日流量回放')
    expect(app.get('.overview-empty').text()).toContain('暂无分钟结果')
    expect(app.get('.overview-empty button').text()).toBe('选择任务')
    app.unmount()
  })
  it('counts only running session jobs and keeps queued and failed results unknown', async () => {
    const pinia = createPinia(), store = useWorkspaceStore(pinia), api = createMockApi()
    const app = mount(App, { global: { plugins: [pinia] } }); await settle()
    const run = await api.status('synthetic-succeeded')
    store.runs = [{ ...run, run_id: 'q', status: 'queued' }, { ...run, run_id: 'r', status: 'running' }, { ...run, run_id: 'f', status: 'failed' }]
    store.activeRun = store.runs[0]!; await settle()
    expect(app.get('.stats').text()).toContain('本会话运行任务01')
    expect(app.get('.stats').text()).toContain('当前页报警—')
    expect(app.get('.recent').text()).not.toContain('工作日流量回放')
    app.unmount()
  })
  it('searches loaded local records and navigates without inventing global APIs', async () => {
    const pinia = createPinia(), store = useWorkspaceStore(pinia), api = createMockApi()
    const status = vi.spyOn(api, 'status'); store.setApi(api)
    const app = mount(App, { global: { plugins: [pinia] }, attachTo: document.body }); await settle()
    await app.get('[aria-label="搜索工作区"]').trigger('click'); await settle()
    await app.get('[placeholder="搜索名称或编号"]').setValue('数据查看')
    await app.get('.search-results button').trigger('click'); await settle()
    expect(app.get('h1').text()).toBe('数据查看'); expect(status).not.toHaveBeenCalled()
    await app.get('[aria-label="本会话通知"]').trigger('click'); await settle()
    expect(app.get('.utility-panel').text()).toContain('本会话暂无通知')
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })); await settle()
    expect(app.find('.utility-panel').exists()).toBe(false)
    app.unmount()
  })
  it('respects system reduced motion and provides a session pause preference', async () => {
    vi.stubGlobal('matchMedia', () => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() }))
    const app = mount(App, { global: { plugins: [createPinia()] } }); await settle()
    expect(app.get('.globe-scene').attributes('data-motion')).toBe('still')
    await app.get('[aria-label="偏好设置"]').trigger('click'); await settle()
    expect(app.get('.utility-panel').text()).toContain('系统减弱动画：已启用')
    await app.get('input[type="checkbox"]').setValue(true)
    expect(app.get('.globe-scene').attributes('data-motion')).toBe('still')
    app.unmount()
  })
})
