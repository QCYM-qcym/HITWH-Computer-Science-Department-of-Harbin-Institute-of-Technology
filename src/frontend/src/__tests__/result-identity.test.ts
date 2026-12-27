import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMockApi } from '../api/mock'
import { useWorkspaceStore } from '../stores/workspace'

afterEach(() => { vi.restoreAllMocks() })
describe('task result boundaries', () => {
  it('does not request evaluation or publish a terminal-state warning after an obsolete status returns', async () => {
    setActivePinia(createPinia())
    const api = createMockApi(), value = await api.status('synthetic-queued')
    let release!: (result: typeof value) => void
    api.status = () => new Promise(resolve => { release = resolve })
    const evaluation = vi.spyOn(api, 'evaluation'), store = useWorkspaceStore(); store.setApi(api)
    const pending = store.compare('synthetic-queued')
    await store.changeScenario('no-labels'); release(value); await pending
    expect(evaluation).not.toHaveBeenCalled(); expect(store.comparisons).toHaveLength(0); expect(store.error).toBe('')
  })
  it('ignores an old comparison failure after reset and invalidates even an identical adapter instance', async () => {
    setActivePinia(createPinia())
    const api = createMockApi(), value = await api.evaluation('synthetic-succeeded')
    let reject!: (error: Error) => void
    api.evaluation = () => new Promise((_resolve, fail) => { reject = fail })
    const store = useWorkspaceStore(); store.setApi(api)
    const failed = store.compare('synthetic-succeeded'); await Promise.resolve(); await Promise.resolve()
    await store.changeScenario('no-labels'); reject(new Error('private old diagnostic')); await failed
    expect(store.error).toBe(''); expect(store.comparisons).toHaveLength(0)
    let release!: (result: typeof value) => void
    api.evaluation = () => new Promise(resolve => { release = resolve })
    store.setApi(api)
    const pending = store.compare('synthetic-succeeded'); await Promise.resolve(); await Promise.resolve()
    store.setApi(api); release(value); await pending
    expect(store.comparisons).toHaveLength(0); expect(store.error).toBe('')
  })
  it('keeps a valid parallel comparison when only the active task changes', async () => {
    setActivePinia(createPinia())
    const api = createMockApi(), status = api.status, evaluation = api.evaluation, value = await evaluation('synthetic-succeeded')
    let release!: (result: typeof value) => void
    api.status = async id => ({ ...await status('synthetic-succeeded'), run_id: id })
    api.evaluation = id => id === 'review-B' ? new Promise(resolve => { release = resolve }) : evaluation(id)
    const store = useWorkspaceStore(); store.setApi(api)
    const pending = store.compare('review-B'); await Promise.resolve(); await Promise.resolve(); await Promise.resolve()
    await store.openRun('synthetic-succeeded')
    release({ ...value, run_id: 'review-B' }); await pending
    expect(store.comparisons.map(x => x.run.run_id)).toEqual(['review-B'])
    expect(store.activeRun?.run_id).toBe('synthetic-succeeded')
  })
  it('treats an early wrong result ID as the first batch failure and cancels pending siblings', async () => {
    setActivePinia(createPinia())
    const api = createMockApi(), value = await api.alarms('synthetic-succeeded', {})
    const signals: AbortSignal[] = []
    api.series = (_id, _query, signal) => new Promise((_resolve, reject) => { signals.push(signal!); signal!.addEventListener('abort', () => reject(new DOMException('', 'AbortError')), { once: true }) })
    api.evaluation = (_id, signal) => new Promise((_resolve, reject) => { signals.push(signal!); signal!.addEventListener('abort', () => reject(new DOMException('', 'AbortError')), { once: true }) })
    api.alarms = async () => ({ ...value, run_id: 'response-B' })
    const store = useWorkspaceStore(); store.setApi(api); await store.openRun('synthetic-succeeded')
    expect(signals).toHaveLength(2); expect(signals.every(x => x.aborted)).toBe(true)
    expect(store.error).toBe('接口响应不符合契约 v1，请检查服务版本。')
    expect(store.loading).toBe(false)
  })
  it('does not restore an old comparison after changing the mock scenario', async () => {
    setActivePinia(createPinia())
    const api = createMockApi(), value = await api.evaluation('synthetic-succeeded')
    let release!: (result: typeof value) => void
    api.evaluation = () => new Promise(resolve => { release = resolve })
    const store = useWorkspaceStore(); store.setApi(api)
    const pending = store.compare('synthetic-succeeded'); await Promise.resolve(); await Promise.resolve()
    await store.changeScenario('no-labels')
    release(value); await pending
    expect(store.comparisons).toHaveLength(0)
    expect(store.error).toBe('')
  })
  for (const method of ['status', 'series', 'alarms', 'evaluation', 'minute'] as const) {
    it(`rejects a mismatched ${method} ID from an injected adapter before storing it`, async () => {
      setActivePinia(createPinia())
      const api = createMockApi()
      if (method === 'status') { const original = api.status; api.status = async id => ({ ...await original(id), run_id: 'response-B' }) }
      if (method === 'series' || method === 'alarms') { const original = api[method]; api[method] = async (id, query) => ({ ...await original(id, query), run_id: 'response-B' }) }
      if (method === 'evaluation') { const original = api.evaluation; api.evaluation = async id => ({ ...await original(id), run_id: 'response-B' }) }
      if (method === 'minute') { const original = api.minute; api.minute = async (id, stamp) => ({ ...await original(id, stamp), run_id: 'response-B' }) }
      const submit = vi.spyOn(api, 'submit'), store = useWorkspaceStore(); store.setApi(api)
      await store.openRun('synthetic-succeeded')
      if (method === 'minute') { await store.selectMinute('2026-01-01T00:01:00Z'); expect(store.minute).toBeNull() }
      else expect([store.series, store.alarms, store.evaluation]).toEqual([null, null, null])
      expect(store.error).toBe('接口响应不符合契约 v1，请检查服务版本。')
      if (method === 'status' || method === 'evaluation') { await store.compare('synthetic-succeeded'); expect(store.comparisons).toHaveLength(0) }
      expect(submit).not.toHaveBeenCalled()
    })
  }
  it('resets both page numbers for a different task without dropping range or page size', async () => {
    setActivePinia(createPinia())
    const api = createMockApi(), status = api.status, series = api.series, alarms = api.alarms, evaluation = api.evaluation
    api.status = async id => ({ ...await status('synthetic-succeeded'), run_id: id })
    api.series = async (id, query) => ({ ...await series('synthetic-succeeded', query), run_id: id })
    api.alarms = async (id, query) => ({ ...await alarms('synthetic-succeeded', query), run_id: id })
    api.evaluation = async id => ({ ...await evaluation('synthetic-succeeded'), run_id: id })
    const store = useWorkspaceStore(); store.setApi(api); await store.openRun('review-A')
    store.query = { start: '2026-01-01T00:00:00Z', end: '2026-01-01T00:04:00Z', page_size: 500, page: 3 }; store.alarmPage = 3
    await store.openRun('review-B')
    expect(store.query).toEqual({ start: '2026-01-01T00:00:00Z', end: '2026-01-01T00:04:00Z', page_size: 500, page: 1 })
    expect(store.alarmPage).toBe(1)
    expect(store.series?.items).toHaveLength(4); expect(store.alarms?.items).toHaveLength(1)
    store.query.page = 3; store.alarmPage = 3
    await store.openRun('review-B')
    expect(store.query.page).toBe(3); expect(store.alarmPage).toBe(3)
  })
})
