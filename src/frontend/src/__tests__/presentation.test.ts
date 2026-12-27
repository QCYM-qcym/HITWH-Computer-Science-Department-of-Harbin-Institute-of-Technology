import { mount, flushPromises } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from '../App.vue'
import { useWorkspaceStore } from '../stores/workspace'
import { createMockApi } from '../api/mock'

async function settle() { await vi.dynamicImportSettled(); await flushPromises() }
function setup() {
  const pinia = createPinia(), store = useWorkspaceStore(pinia), api = createMockApi()
  store.setApi(api)
  const app = mount(App, { global: { plugins: [pinia] }, attachTo: document.body })
  return { app, store, api }
}
function key(key: string, shiftKey = false) { window.dispatchEvent(new KeyboardEvent('keydown', { key, shiftKey, cancelable: true })) }
afterEach(() => { vi.unstubAllEnvs(); vi.unstubAllGlobals() })

describe('presentation path', () => {
  it('opens the four-minute sample directly with fresh range and original evaluation', async () => {
    const { app, store } = setup(); await settle()
    store.query = { start: '2027-01-01T00:00:00Z', page: 8, page_size: 500 }; store.alarmPage = 3
    await app.get('[data-test="open-example"]').trigger('click'); await settle(); await settle()
    expect(app.get('h1').text()).toBe('异常分析')
    expect(store.activeRun?.run_id).toBe('synthetic-succeeded')
    expect(store.query).toEqual({ page: 1, page_size: 100 }); expect(store.alarmPage).toBe(1)
    expect(store.series?.items).toHaveLength(4)
    expect(store.evaluation?.metrics).toMatchObject({ tp: 0, fp: 1, tn: 1, fn: 1 })
    expect(app.get('[aria-label="起点 UTC"]').element).toHaveProperty('value', '')
    app.unmount()
  })
  it('does not send a synthetic ID or expose a sample launcher in HTTP mode', async () => {
    vi.stubEnv('VITE_API_MODE', 'http')
    const { app, store, api } = setup(), status = vi.spyOn(api, 'status'); await settle()
    expect(app.find('[data-test="open-example"]').exists()).toBe(false)
    await store.openExample()
    expect(status).not.toHaveBeenCalled(); expect(store.activeRun).toBeNull()
    app.unmount()
  })
  it('guides a fresh HTTP analysis page to registered tasks without mentioning a synthetic sample', async () => {
    vi.stubEnv('VITE_API_MODE', 'http')
    const { app } = setup(); await settle()
    await app.get('[data-nav="analysis"]').trigger('click'); await settle()
    expect(app.get('.panel.empty').text()).toContain('按编号查询已完成任务')
    expect(app.get('.panel.empty').text()).not.toContain('合成样例')
    await app.get('.panel.empty button').trigger('click'); await settle()
    expect(app.get('h1').text()).toBe('检测任务')
    app.unmount()
  })
  it('keeps the selected mock failure scenario rather than fabricating a successful sample', async () => {
    const { app, store } = setup(); await settle()
    await store.changeScenario('failed')
    await app.get('[data-test="open-example"]').trigger('click'); await settle()
    expect(store.activeRun?.status).toBe('failed')
    expect(store.series).toBeNull(); expect(store.evaluation).toBeNull()
    expect(app.get('.analysis-shortcuts .button-row button').attributes('disabled')).toBeDefined()
    app.unmount()
  })
  it('resets both the visible filters and query when reloading the sample in analysis', async () => {
    const { app, store } = setup(); await settle()
    await app.get('[data-test="open-example"]').trigger('click'); await settle()
    await app.get('[aria-label="起点 UTC"]').setValue('2027-01-01T00:00:00Z')
    await app.get('.range-form').trigger('submit'); await settle()
    expect(store.series?.total).toBe(0)
    await app.get('.analysis-shortcuts > button').trigger('click'); await settle()
    expect(store.series?.total).toBe(4)
    expect(store.query.start).toBeUndefined()
    expect(app.get('[aria-label="起点 UTC"]').element).toHaveProperty('value', '')
    app.unmount()
  })
  it('locates alarm and whole missed episode, retains null/zero and shows raw point values', async () => {
    const { app, store, api } = setup()
    const original = api.minute
    api.minute = async (id, stamp) => { const d = await original(id, stamp); return stamp.endsWith('00:01:00Z') ? { ...d, point: { ...d.point, flow_count: 0 } } : d }
    await settle(); await app.get('[data-test="open-example"]').trigger('click'); await settle()
    const evaluation = JSON.stringify(store.evaluation)
    await app.get('.analysis-shortcuts .button-row button').trigger('click'); await settle()
    expect(store.minute?.point.timestamp).toBe('2026-01-01T00:02:00Z')
    expect(app.get('.minute-summary').text()).toContain('检测状态报警')
    expect(document.activeElement).toBe(app.get('.minute-panel').element)
    await app.get('.analysis-shortcuts .button-row button:nth-child(2)').trigger('click'); await settle()
    expect(app.get('.minute-summary').text()).toContain('历史预热')
    expect(app.get('.minute-summary').text().match(/未提供/g)).toHaveLength(3)
    expect(app.get('[data-test="minute-unscored"]').text()).toContain('不计入可评分分钟')
    await app.get('.minute-nav button:last-child').trigger('click'); await settle()
    expect(store.minute?.point).toMatchObject({ score: 1, threshold: 1, alarm: false, flow_count: 0 })
    expect(app.get('.minute-summary').text()).toContain('流记录数0')
    expect(app.get('.feature-table tbody tr').findAll('td')[1]!.text()).toBe('0')
    expect(JSON.stringify(store.evaluation)).toBe(evaluation)
    app.unmount()
  })
  it('disables record stepping for details outside the current result page', async () => {
    const { app, store } = setup(); await settle()
    await app.get('[data-test="open-example"]').trigger('click'); await settle()
    await store.selectMinute('2026-01-01T00:00:00Z')
    store.query = { start: '2026-01-01T00:03:00Z', page: 1, page_size: 100 }; await store.loadResults(); await settle()
    expect(app.get('.minute-nav').text()).toContain('不在当前结果页')
    expect(app.get('.minute-nav button:first-child').attributes('disabled')).toBeDefined()
    expect(app.get('.minute-nav button:last-child').attributes('disabled')).toBeDefined()
    app.unmount()
  })
  it('does not steal focus when a pending minute request finishes after applying a range', async () => {
    const { app, store, api } = setup(); await settle()
    await app.get('[data-test="open-example"]').trigger('click'); await settle()
    const detail = await api.minute('synthetic-succeeded', '2026-01-01T00:02:00Z')
    let release!: () => void
    api.minute = () => new Promise(resolve => { release = () => resolve(detail) })
    await app.get('.analysis-shortcuts .button-row button').trigger('click')
    const apply = app.get('.range-form button'); (apply.element as HTMLButtonElement).focus()
    await app.get('.range-form').trigger('submit'); await settle()
    release(); await settle()
    expect(document.activeElement).toBe(apply.element)
    expect(store.minute?.point.timestamp).toBe(detail.point.timestamp)
    app.unmount()
  })
  it('ignores an older minute response after a faster second selection', async () => {
    const { app, store, api } = setup(); await settle()
    await app.get('[data-test="open-example"]').trigger('click'); await settle()
    const alarm = await api.minute('synthetic-succeeded', '2026-01-01T00:02:00Z'), original = api.minute
    let release!: () => void
    api.minute = (id, stamp) => stamp === alarm.point.timestamp ? new Promise(resolve => { release = () => resolve(alarm) }) : original(id, stamp)
    await app.get('.analysis-shortcuts .button-row button').trigger('click')
    await app.get('.analysis-shortcuts .button-row button:nth-child(2)').trigger('click'); await settle()
    expect(store.minute?.point.timestamp).toBe('2026-01-01T00:00:00Z')
    release(); await settle()
    expect(store.minute?.point.timestamp).toBe('2026-01-01T00:00:00Z')
    expect(document.activeElement).toBe(app.get('.minute-panel').element)
    app.unmount()
  })
})

describe('overlay keyboard focus', () => {
  it('returns from search to its launcher, traps Tab, and focuses content after navigation', async () => {
    const { app } = setup(); await settle()
    const launcher = app.get('[aria-label="搜索工作区"]'); (launcher.element as HTMLElement).focus()
    await launcher.trigger('click'); await settle()
    expect(document.activeElement).toBe(app.get('[placeholder="搜索名称或编号"]').element)
    expect(app.get('main').attributes('inert')).toBeDefined()
    const last = app.get('.search-results button:last-child'); (last.element as HTMLElement).focus()
    key('Tab'); await settle()
    expect(document.activeElement).toBe(app.get('[aria-label="关闭面板"]').element)
    key('Tab', true); await settle()
    expect(document.activeElement).toBe(last.element)
    key('Escape'); await settle()
    expect(document.activeElement).toBe(launcher.element)
    expect(app.get('main').attributes('inert')).toBeUndefined()
    expect(document.body.style.overflow).toBe('')
    await launcher.trigger('click'); await settle()
    await app.get('.search-results button:nth-child(2)').trigger('click'); await settle()
    expect(document.activeElement).toBe(app.get('#workspace-content').element)
    app.unmount()
  })
  it('keeps expanded trend keyboard focus inside and restores the expand control', async () => {
    const { app } = setup(); await settle()
    const launcher = app.get('[aria-label="展开趋势图"]'); (launcher.element as HTMLElement).focus()
    await launcher.trigger('click'); await settle()
    expect(document.activeElement).toBe(app.get('[aria-label="趋势时间范围"]').element)
    expect(app.get('.sidebar').attributes('inert')).toBeDefined()
    ;(app.get('[aria-label="收起趋势图"]').element as HTMLElement).focus()
    key('Tab'); await settle()
    expect(document.activeElement).toBe(app.get('[aria-label="趋势时间范围"]').element)
    key('Escape'); await settle()
    expect(document.activeElement).toBe(launcher.element)
    app.unmount()
  })
  it('focuses the current drawer page and closes only the topmost nested panel', async () => {
    const { app } = setup(); await settle()
    const launcher = app.get('[aria-label="打开导航"]'); (launcher.element as HTMLElement).focus()
    await launcher.trigger('click'); await settle()
    expect(document.activeElement).toBe(app.get('[data-nav="overview"]').element)
    const preferences = app.get('[aria-label="偏好设置"]'); (preferences.element as HTMLElement).focus()
    await preferences.trigger('click'); await settle()
    key('Escape'); await settle()
    expect(app.get('.app-shell').classes()).toContain('nav-open')
    expect(document.activeElement).toBe(preferences.element)
    key('Escape'); await settle()
    expect(app.get('.app-shell').classes()).not.toContain('nav-open')
    expect(document.activeElement).toBe(launcher.element)
    app.unmount()
  })
  it('restores pre-existing scroll style when unmounted with a panel open', async () => {
    document.body.style.overflow = 'clip'
    const { app } = setup(); await settle()
    await app.get('[aria-label="本会话通知"]').trigger('click'); await settle()
    expect(document.body.style.overflow).toBe('hidden')
    app.unmount()
    expect(document.body.style.overflow).toBe('clip')
    document.body.style.overflow = ''
  })
})
