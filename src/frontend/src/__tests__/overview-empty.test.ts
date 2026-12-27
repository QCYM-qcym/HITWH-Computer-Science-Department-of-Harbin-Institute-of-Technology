import { mount, flushPromises } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { describe, expect, it, vi } from 'vitest'
import App from '../App.vue'
import { createMockApi } from '../api/mock'
import { useWorkspaceStore } from '../stores/workspace'

async function settle() { await vi.dynamicImportSettled(); await flushPromises() }
async function completed(api = createMockApi()) {
  const pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(api)
  const app = mount(App, { global: { plugins: [pinia] } }); await settle()
  await store.openRun('synthetic-succeeded'); await settle()
  return { app, store }
}

describe('overview empty result guidance', () => {
  it('reproduces an applied empty range without telling a completed task to finish', async () => {
    const { app, store } = await completed()
    const evaluation = JSON.stringify(store.evaluation)
    try {
      await app.get('[data-nav="analysis"]').trigger('click'); await settle()
      await app.get('[aria-label="起点 UTC"]').setValue('2027-01-01T00:00:00Z')
      await app.get('.range-form').trigger('submit'); await settle()
      await app.get('[data-nav="overview"]').trigger('click'); await settle()
      expect(app.get('.overview-empty').text()).toContain('当前筛选范围没有分钟记录')
      expect(app.get('.overview-empty').text()).not.toContain('完成任务后')
      expect(app.get('.stats').text()).toContain('当前页分钟0')
      expect(app.text()).not.toContain('1,440')
      await app.get('.overview-empty button').trigger('click'); await settle()
      expect(app.get('h1').text()).toBe('异常分析')
      expect((app.get('[aria-label="起点 UTC"]').element as HTMLInputElement).value).toBe('2027-01-01T00:00:00Z')
      expect(JSON.stringify(store.evaluation)).toBe(evaluation)
    } finally { app.unmount() }
  })
  it('distinguishes an empty page from an empty range and returns to page one', async () => {
    const { app, store } = await completed()
    const evaluation = JSON.stringify(store.evaluation)
    try {
      store.query = { page: 2, page_size: 100, start: '2026-01-01T00:00:00Z' }
      await store.loadResults(); await settle()
      expect(app.get('.overview-empty').text()).toContain('当前页没有分钟记录')
      expect(app.get('.overview-empty').text()).toContain('4 条')
      expect(app.get('.overview-empty button').text()).toBe('返回第一页')
      await app.get('.overview-empty button').trigger('click'); await settle()
      expect(store.query).toEqual({ page: 1, page_size: 100, start: '2026-01-01T00:00:00Z' })
      expect(store.series?.items).toHaveLength(4)
      expect(app.find('.overview-empty').exists()).toBe(false)
      expect(JSON.stringify(store.evaluation)).toBe(evaluation)
    } finally { app.unmount() }
  })
  it('labels all-null flow while keeping minute counts and scores available', async () => {
    const api = createMockApi(), series = api.series
    api.series = async (id, query) => { const page = await series(id, query); return { ...page, items: page.items.map(point => ({ ...point, flow_count: null })) } }
    const { app, store } = await completed(api)
    try {
      expect(app.get('.overview-empty').text()).toContain('流量字段均未提供')
      expect(app.get('.stats').text()).toContain('当前页分钟4')
      expect(app.get('.stats').text()).toContain('当前页有效分钟3')
      expect(app.get('.stats').text()).toContain('当前页报警1')
      expect(store.series?.items.every(point => point.flow_count === null)).toBe(true)
      expect(app.get('.overview-empty button').text()).toBe('查看分钟明细')
      expect(app.text()).not.toContain('1,440')
    } finally { app.unmount() }
  })
  it('keeps genuine zero flow as a chart value rather than missing flow', async () => {
    const api = createMockApi(), series = api.series
    api.series = async (id, query) => { const page = await series(id, query); return { ...page, total: 1, items: [{ ...page.items[1]!, flow_count: 0 }] } }
    const { app, store } = await completed(api)
    try {
      expect(app.find('.overview-empty').exists()).toBe(false)
      expect(app.find('.overview-chart').exists()).toBe(true)
      expect(store.series?.items[0]?.flow_count).toBe(0)
    } finally { app.unmount() }
  })
  it.each(['running', 'failed'] as const)('gives task guidance for %s without showing completed results', async status => {
    const pinia = createPinia(), store = useWorkspaceStore(pinia), api = createMockApi()
    store.setApi(api); store.activeRun = await api.status('synthetic-' + status); store.runs = [store.activeRun]
    const app = mount(App, { global: { plugins: [pinia] } }); await settle()
    try {
      expect(app.get('.overview-empty').text()).toContain(status === 'running' ? '任务尚未完成' : '任务失败')
      expect(app.get('.stats').text()).toContain('当前页分钟—')
      expect(app.text()).not.toContain('1,440')
      await app.get('.overview-empty button').trigger('click'); await settle()
      expect(app.get('h1').text()).toBe('检测任务')
    } finally { app.unmount() }
  })
})
