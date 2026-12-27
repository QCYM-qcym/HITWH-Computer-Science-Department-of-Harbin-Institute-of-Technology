import { mount, flushPromises } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from '../App.vue'
import { createMockApi } from '../api/mock'
import { useWorkspaceStore } from '../stores/workspace'

async function settle() { await vi.dynamicImportSettled(); await flushPromises() }
afterEach(() => { vi.unstubAllEnvs() })

describe('workspace evaluation presentation', () => {
  it('keeps a missing alarm decision distinct from an explicit false decision', async () => {
    const api = createMockApi(), series = api.series
    api.series = async (id, query, signal) => { const page = await series(id, query, signal); return { ...page, items: page.items.map(point => point.timestamp.endsWith('00:01:00Z') ? { ...point, alarm: null } : point) } }
    const pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(api)
    const app = mount(App, { global: { plugins: [pinia] } })
    await settle(); await store.openRun('synthetic-succeeded'); await app.get('[data-nav="analysis"]').trigger('click'); await settle()
    const row = app.findAll('.chart-panel tbody tr').find(x => x.text().includes('00:01:00'))!
    expect(row.get('.badge').text()).toBe('未提供')
    expect(row.get('.badge').classes()).not.toContain('succeeded')
    expect(store.evaluation?.metrics?.fpr).toBe(0.5)
    app.unmount()
  })
  it('identifies a selected synthetic comparison separately from the active HTTP task', async () => {
    vi.stubEnv('VITE_API_MODE', 'http')
    const api = createMockApi(), status = api.status, evaluation = api.evaluation
    api.status = async id => ({ ...await status('synthetic-succeeded'), run_id: id, evidence_kind: id === 'review-B' ? 'SYNTHETIC_ONLY' : 'REAL_DATA' })
    api.evaluation = async id => ({ ...await evaluation('synthetic-succeeded'), run_id: id, evidence_kind: id === 'review-B' ? 'SYNTHETIC_ONLY' : 'REAL_DATA' })
    const pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(api)
    const app = mount(App, { global: { plugins: [pinia] } })
    await settle(); await store.openRun('synthetic-succeeded'); await store.compare('review-B')
    await app.get('[data-nav="comparison"]').trigger('click'); await settle()
    await app.get('[aria-label="评价任务"]').setValue('review-B'); await settle()
    expect(app.get('[aria-label="所示评价任务"]').text()).toContain('SYNTHETIC_ONLY')
    expect(app.get('.workspace-context').text()).toContain('REAL_DATA')
    expect(app.get('.export-panel').text()).toContain('synthetic-succeeded')
    app.unmount()
  })
  it('recovers independently from positive-total minute and alarm pages without clearing the range', async () => {
    const pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(createMockApi())
    const app = mount(App, { global: { plugins: [pinia] } })
    await settle(); await store.openRun('synthetic-succeeded')
    store.query = { start: '2026-01-01T00:00:00Z', end: '2026-01-01T00:04:00Z', page: 2, page_size: 100 }; store.alarmPage = 2
    await store.loadResults(); await app.get('[data-nav="analysis"]').trigger('click'); await settle()
    const alarms = app.findAll('.analysis-grid .panel').find(x => x.get('h3').text() === '报警记录')!
    expect(alarms.text()).toContain('当前报警页为空')
    expect(alarms.text()).not.toContain('没有报警记录')
    await alarms.findAll('button').find(x => x.text() === '返回报警第一页')!.trigger('click'); await settle()
    expect(store.alarmPage).toBe(1); expect(store.query.page).toBe(2)
    await app.get('.chart-result-state button').trigger('click'); await settle()
    expect(store.query).toMatchObject({ page: 1, page_size: 100, start: '2026-01-01T00:00:00Z' })
    expect(store.series?.items).toHaveLength(4); expect(store.evaluation?.metrics?.fpr).toBe(0.5)
    app.unmount()
  })
  it('shows the unavailable service reason for known background labels separately from missing labels', async () => {
    const pinia = createPinia(), store = useWorkspaceStore(pinia), api = createMockApi(); store.setApi(api)
    const app = mount(App, { global: { plugins: [pinia] } })
    await settle(); await store.openRun('synthetic-succeeded')
    // W1 R10 core-produced background-only evaluation; no metric is computed here.
    store.evaluation = { ...store.evaluation!, available: false, reason: 'No aligned normal/primary-attack labels', metrics: null, normal_coverage: { eligible: 0, total: 0 }, attack_coverage: { eligible: 0, total: 0 }, excluded_attack_minutes: 0, background_only_minutes: 2, intervals: [] }
    await app.get('[data-nav="analysis"]').trigger('click'); await settle()
    expect(app.get('.missed-panel').text()).toContain('No aligned normal/primary-attack labels')
    expect(app.get('.missed-panel').text()).toContain('仅背景标签分钟：2')
    expect(app.get('.missed-panel').text()).not.toContain('标签缺失')
    store.evaluation = await createMockApi('no-labels').evaluation('synthetic-succeeded'); await settle()
    expect(app.get('.missed-panel').text()).toContain('No labels')
    expect(app.get('.missed-panel').text()).toContain('标签缺失')
    app.unmount()
  })
  it('does not silently reuse a cached comparison after the active result read fails', async () => {
    const api = createMockApi(), alarms = api.alarms, pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(api)
    const app = mount(App, { global: { plugins: [pinia] } })
    await settle(); await store.openRun('synthetic-succeeded'); await store.compare('synthetic-succeeded')
    await app.get('[data-nav="comparison"]').trigger('click'); await settle()
    api.alarms = async () => { throw new Error('private network detail') }
    await store.loadResults(); await settle()
    expect(app.find('.metric-strip').exists()).toBe(false)
    expect(app.get('.comparison-empty').text()).toContain('当前任务评价尚未读取')
    api.alarms = alarms
    await app.get('.comparison-empty button').trigger('click'); await settle()
    expect(app.get('.metric-strip').text()).toContain('50.0%')
    expect(store.activeRun?.run_id).toBe('synthetic-succeeded')
    app.unmount()
  })
  it('uses the refreshed active evaluation when that run was already in the comparison list', async () => {
    const api = createMockApi(), pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(api)
    const app = mount(App, { global: { plugins: [pinia] } })
    await settle(); await store.openRun('synthetic-succeeded'); await store.compare('synthetic-succeeded')
    await app.get('[data-nav="comparison"]').trigger('click'); await settle()
    expect(app.find('.metric-strip').exists()).toBe(true)
    api.evaluation = createMockApi('no-labels').evaluation
    await store.loadResults(); await settle()
    expect(app.find('.metric-strip').exists()).toBe(false)
    expect(app.get('[role="status"]').text()).toContain('No labels')
    expect(store.comparisons).toHaveLength(1)
    app.unmount()
  })
  it('distinguishes unread results from an empty range and can retry the same task in place', async () => {
    const api = createMockApi(), alarms = api.alarms
    api.alarms = async () => { throw new Error('private failure') }
    const pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(api)
    store.query = { page: 1, page_size: 100, start: '2026-01-01T00:01:00Z', end: '2026-01-01T00:03:00Z' }
    const app = mount(App, { global: { plugins: [pinia] } })
    await settle(); await store.openRun('synthetic-succeeded'); await app.get('[data-nav="analysis"]').trigger('click'); await settle()
    expect(app.get('.chart-result-state').text()).toContain('结果尚未读取')
    expect(app.get('.chart-panel .pagination').text()).toContain('当前页 — 条 / 范围内 — 条')
    expect(app.get('.missed-panel').text()).toContain('完整评价尚未读取')
    api.alarms = alarms
    await app.get('.chart-result-state button').trigger('click'); await settle()
    expect(store.activeRun?.run_id).toBe('synthetic-succeeded')
    expect(store.series?.items).toHaveLength(2)
    expect(store.query.start).toBe('2026-01-01T00:01:00Z')
    expect(store.evaluation?.metrics).toMatchObject({ tp: 0, fp: 1, tn: 1, fn: 1 })
    app.unmount()
  })
  it('shows one compact source identity and real HTTP evidence without a synthetic claim', async () => {
    vi.stubEnv('VITE_API_MODE', 'http')
    const api = createMockApi(), status = api.status, evaluation = api.evaluation
    api.status = async id => ({ ...await status(id), evidence_kind: 'REAL_DATA' })
    api.evaluation = async id => ({ ...await evaluation(id), evidence_kind: 'REAL_DATA' })
    const pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(api)
    const app = mount(App, { global: { plugins: [pinia] } })
    await settle(); await store.openRun('synthetic-succeeded'); await app.get('[data-nav="comparison"]').trigger('click'); await settle()
    expect(app.get('.workspace-context').text()).toContain('REAL_DATA')
    expect(app.get('.workspace-context').text()).toContain('synthetic-succeeded')
    expect(app.find('.evidence-banner').exists()).toBe(false)
    expect(app.get('.comparison-view').text()).not.toContain('合成数值')
    app.unmount()
  })
  it('ties metric cards and counts to the explicitly selected task without changing evaluation', async () => {
    const api = createMockApi(), status = api.status, evaluation = api.evaluation
    api.status = async id => ({ ...await status('synthetic-succeeded'), run_id: id })
    api.evaluation = async id => id === 'synthetic-unlabelled' ? { ...await createMockApi('no-labels').evaluation('synthetic-succeeded'), run_id: id } : evaluation(id)
    const pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(api)
    const app = mount(App, { global: { plugins: [pinia] } })
    await settle(); await store.openRun('synthetic-succeeded'); await store.compare('synthetic-unlabelled')
    await app.get('[data-nav="comparison"]').trigger('click'); await settle()
    const original = JSON.stringify(store.evaluation)
    expect(app.get('[aria-label="所示评价任务"]').text()).toContain('synthetic-succeeded')
    expect(app.get('.confusion-grid').text()).toContain('漏报 FN1')
    await app.get('[aria-label="评价任务"]').setValue('synthetic-unlabelled'); await settle()
    expect(app.get('[aria-label="所示评价任务"]').text()).toContain('synthetic-unlabelled')
    expect(app.find('.metric-strip').exists()).toBe(false)
    expect(app.get('[role="status"]').text()).toContain('No labels')
    await app.get('[aria-label="评价任务"]').setValue('synthetic-succeeded'); await settle()
    expect(app.get('.metric-strip').text()).toContain('50.0%')
    expect(JSON.stringify(store.evaluation)).toBe(original)
    expect(app.text()).not.toMatch(/W1|W2/)
    expect(app.text()).toContain('共同有效分钟')
    app.unmount()
  })
})
