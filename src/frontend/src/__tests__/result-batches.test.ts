import { afterEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { mount, flushPromises } from '@vue/test-utils'
import { createMockApi } from '../api/mock'
import { useWorkspaceStore } from '../stores/workspace'
import App from '../App.vue'

afterEach(() => { vi.restoreAllMocks() })

describe('result read batches', () => {
  it('cancels sibling reads on the first failure and retries the same run without a new POST', async () => {
    setActivePinia(createPinia())
    const api = createMockApi(), originals = { series: api.series, alarms: api.alarms, evaluation: api.evaluation }
    const submit = vi.spyOn(api, 'submit')
    let seriesSignal: AbortSignal | undefined, evaluationSignal: AbortSignal | undefined
    api.series = (_id, _query, signal) => new Promise((_resolve, reject) => { seriesSignal = signal; signal?.addEventListener('abort', () => reject(new DOMException('', 'AbortError')), { once: true }) })
    api.evaluation = (_id, signal) => new Promise((_resolve, reject) => { evaluationSignal = signal; signal?.addEventListener('abort', () => reject(new DOMException('', 'AbortError')), { once: true }) })
    api.alarms = async () => { throw new Error('private path and diagnostic') }
    const store = useWorkspaceStore(); store.setApi(api)
    await store.openRun('synthetic-succeeded')
    expect(seriesSignal?.aborted).toBe(true)
    expect(evaluationSignal?.aborted).toBe(true)
    expect(store.loading).toBe(false)
    expect([store.series, store.alarms, store.evaluation]).toEqual([null, null, null])
    expect(store.error).toBe('连接失败，请检查服务后重试。')
    Object.assign(api, originals)
    await store.loadResults()
    expect(store.activeRun?.run_id).toBe('synthetic-succeeded')
    expect(store.series?.items).toHaveLength(4)
    expect(store.alarms?.total).toBe(1)
    expect(store.evaluation?.metrics).toMatchObject({ tp: 0, fp: 1, tn: 1, fn: 1 })
    expect(store.error).toBe('')
    expect(submit).not.toHaveBeenCalled()
  })
  it('keeps a newer success when an older read of the same run ignores abort then fails late', async () => {
    setActivePinia(createPinia())
    const api = createMockApi(), original = api.series
    const store = useWorkspaceStore(); store.setApi(api); await store.openRun('synthetic-succeeded')
    let rejectOld!: (error: Error) => void, oldSignal: AbortSignal | undefined
    api.series = (_id, _query, signal) => new Promise((_resolve, reject) => { rejectOld = reject; oldSignal = signal })
    const older = store.loadResults()
    api.series = original
    await store.loadResults()
    expect(oldSignal?.aborted).toBe(true)
    const result = JSON.stringify([store.series, store.alarms, store.evaluation])
    rejectOld(new Error('late private failure')); await older
    expect(JSON.stringify([store.series, store.alarms, store.evaluation])).toBe(result)
    expect(store.error).toBe(''); expect(store.loading).toBe(false)
    expect(store.series?.total).toBe(4)
  })
  it('does not let an obsolete finally detach the newer pending batch', async () => {
    setActivePinia(createPinia())
    const store = useWorkspaceStore(), api = createMockApi()
    store.setApi(api); await store.openRun('synthetic-succeeded')
    const pending: { signal?: AbortSignal; reject: (error: Error) => void }[] = []
    api.series = (_id, _query, signal) => new Promise((_resolve, reject) => { pending.push({ signal, reject }) })
    const older = store.loadResults(), newer = store.loadResults()
    pending[0]!.reject(new Error('old failure')); await older
    expect(store.loading).toBe(true); expect(store.error).toBe('')
    store.stopTracking()
    expect(pending[1]!.signal?.aborted).toBe(true)
    pending[1]!.reject(new Error('unloaded failure')); await newer
    expect(store.error).toBe(''); expect(store.loading).toBe(false)
  })
  for (const action of ['switch task', 'replace adapter', 'unmount'] as const) {
    it(`cancels and invalidates pending results on ${action}`, async () => {
      const pinia = createPinia(), store = useWorkspaceStore(pinia), api = createMockApi()
      store.setApi(api)
      const wrapper = action === 'unmount' ? mount(App, { global: { plugins: [pinia] } }) : undefined
      if (wrapper) { await vi.dynamicImportSettled(); await flushPromises() }
      await store.openRun('synthetic-succeeded')
      let signal: AbortSignal | undefined, rejectRead!: (error: Error) => void
      api.series = (_id, _query, value) => new Promise((_resolve, reject) => { signal = value; rejectRead = reject })
      const pending = store.loadResults()
      try {
        if (action === 'switch task') await store.openRun('synthetic-failed')
        else if (action === 'replace adapter') store.setApi(createMockApi())
        else wrapper!.unmount()
        expect(signal?.aborted).toBe(true)
        expect(store.loading).toBe(false)
      } finally { rejectRead(new Error('late private failure')); await pending; wrapper?.unmount() }
      expect(store.error).toBe('')
      expect(store.activeRun?.status).toBe(action === 'switch task' ? 'failed' : 'succeeded')
      if (action !== 'unmount') expect(store.series).toBeNull()
    })
  }
})
