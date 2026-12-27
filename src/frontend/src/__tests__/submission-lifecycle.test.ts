import { afterEach, describe, expect, it, vi } from 'vitest'
import { createPinia } from 'pinia'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { useWorkspaceStore } from '../stores/workspace'
import { createMockApi } from '../api/mock'
import { createHttpApi } from '../api/http'
import { decode } from '../api/contract'
import TasksView from '../views/TasksView.vue'
import App from '../App.vue'
import fixture from '@fixtures/contracts-v1.json'
import type { RunAccepted, RunRequest } from '../types'

const request = decode('RunRequest', fixture.request)
function deferred<T>() { let resolve!: (value: T) => void, reject!: (reason: unknown) => void; const promise = new Promise<T>((yes, no) => { resolve = yes; reject = no }); return { promise, resolve, reject } }
let wrapper: VueWrapper | undefined
afterEach(() => { wrapper?.unmount(); wrapper = undefined; vi.unstubAllGlobals(); document.body.innerHTML = '' })

describe('submission identity and lifetime', () => {
  it('keeps a failed lookup separate from historical accepted IDs and offers that receipt explicitly', async () => {
    const api = createMockApi(); api.status = async () => { throw new Error('offline') }
    const pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(api)
    wrapper = mount(TasksView, { global: { plugins: [pinia] } })
    await store.submit(request); await flushPromises()
    await store.openRun('another-lookup-B'); await flushPromises()
    expect(wrapper.get('.task-state').text()).not.toContain('synthetic-session-1')
    expect(wrapper.get('.receipt-known').text()).toContain('synthetic-session-1')
    expect(wrapper.get('.receipt-known').text()).toContain('按此编号查询')
    expect(store.currentSubmission).toMatchObject({ state: 'accepted', runId: 'synthetic-session-1' })
  })
  it('exposes late original-source receipts as history without a current-source query action', async () => {
    const receipt = deferred<RunAccepted>(), api = createMockApi(); api.submit = () => receipt.promise
    const pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(api)
    wrapper = mount(TasksView, { global: { plugins: [pinia] } })
    const sending = store.submit(request); store.setApi(createMockApi())
    receipt.resolve({ run_id: 'known-original-source', status: 'queued' }); await sending; await flushPromises()
    const history = wrapper.get('.receipt-history')
    expect(history.text()).toContain('known-original-source')
    expect(history.text()).toContain('保留原来源回执')
    expect(history.find('button').exists()).toBe(false)
    expect(store.acceptedRunIds).toEqual([])
    expect(store.activeRun).toBeNull()
  })
  it('does not offer polling recovery for a completed old task while a new POST waits', async () => {
    const receipt = deferred<RunAccepted>(), api = createMockApi(); api.submit = () => receipt.promise
    const pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(api)
    await store.openRun('synthetic-succeeded')
    wrapper = mount(TasksView, { global: { plugins: [pinia] } })
    const sending = store.submit(request); await flushPromises()
    expect(wrapper.get('.task-state').text()).not.toContain('恢复追踪')
    expect(wrapper.get('.task-state').text()).not.toContain('已停止页面轮询')
    receipt.resolve({ run_id: 'known-B', status: 'queued' }); await sending; store.stopTracking()
  })
  it('does not send an invalid local request or turn it into unknown acceptance', async () => {
    const fetcher = vi.fn(async () => new Response())
    const pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(createHttpApi(fetcher))
    wrapper = mount(TasksView, { global: { plugins: [pinia] } })
    await store.submit({ ...request, path: '/private/not-a-request-field' } as RunRequest); await flushPromises()
    expect(fetcher).not.toHaveBeenCalled()
    expect(store.unknownSubmissions).toEqual([])
    expect(store.submitting).toBe(false)
    expect(wrapper.text()).toContain('尚未发送')
    expect(wrapper.text()).not.toContain('/private/')
  })
  it('blocks concurrent activation while waiting for the same receipt', async () => {
    const receipt = deferred<RunAccepted>(), api = createMockApi()
    api.submit = vi.fn(() => receipt.promise); api.status = vi.fn(async () => { throw new Error('offline') })
    const store = useWorkspaceStore(createPinia()); store.setApi(api)
    const first = store.submit(request)
    await store.submit(request, true)
    expect(api.submit).toHaveBeenCalledTimes(1)
    expect(store.submitting).toBe(true)
    receipt.resolve({ run_id: 'known-B', status: 'queued' }); await first; await flushPromises()
    expect(store.acceptedRunIds).toEqual(['known-B'])
    expect(store.submitting).toBe(false)
  })
  it('keeps a late old-source accepted ID in its receipt without polling the new adapter', async () => {
    const oldReceipt = deferred<RunAccepted>(), newReceipt = deferred<RunAccepted>()
    const old = createMockApi(), fresh = createMockApi()
    old.submit = () => oldReceipt.promise; fresh.submit = () => newReceipt.promise
    old.status = vi.fn(async () => { throw new Error('old offline') }); fresh.status = vi.fn(async () => { throw new Error('new offline') })
    const store = useWorkspaceStore(createPinia()); store.setApi(old)
    const previous = store.submit(request)
    store.setApi(fresh)
    const current = store.submit(request)
    oldReceipt.resolve({ run_id: 'known-old-A', status: 'queued' }); await previous
    expect(store.submitting).toBe(true)
    expect(store.currentSubmission?.state).toBe('sending')
    expect(store.acceptedRunIds).toEqual([])
    expect(store.previousSourceSubmissions).toMatchObject([{ state: 'accepted', runId: 'known-old-A' }])
    expect(old.status).not.toHaveBeenCalled(); expect(fresh.status).not.toHaveBeenCalled()
    newReceipt.resolve({ run_id: 'known-new-B', status: 'queued' }); await current; await flushPromises()
    expect(store.acceptedRunIds).toEqual(['known-new-B'])
    expect(vi.mocked(fresh.status).mock.calls[0]?.[0]).toBe('known-new-B')
  })
  it('keeps an old-source late failure from replacing a newer accepted receipt', async () => {
    const receipt = deferred<RunAccepted>(), old = createMockApi(), fresh = createMockApi()
    old.submit = () => receipt.promise; fresh.status = async () => { throw new Error('offline') }
    const store = useWorkspaceStore(createPinia()); store.setApi(old)
    const previous = store.submit(request)
    store.setApi(fresh); await store.submit(request); await flushPromises()
    receipt.reject(new TypeError('/private/old-error')); await previous
    expect(store.currentSubmission).toMatchObject({ state: 'accepted', runId: 'synthetic-session-1' })
    expect(store.previousSourceSubmissions[0]?.state).toBe('unknown')
    expect(store.unknownSubmissions).toEqual([])
  })
  it('retains a trusted late receipt without starting polling after App unmount', async () => {
    const receipt = deferred<RunAccepted>(), api = createMockApi()
    api.submit = () => receipt.promise; api.status = vi.fn(async () => { throw new Error('offline') })
    const pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(api)
    wrapper = mount(App, { global: { plugins: [pinia], stubs: { GlobeScene: true } } })
    await vi.dynamicImportSettled(); await flushPromises()
    const sending = store.submit(request)
    wrapper.unmount(); wrapper = undefined
    receipt.resolve({ run_id: 'known-after-exit', status: 'queued' }); await sending; await flushPromises()
    expect(store.currentSubmission).toMatchObject({ state: 'accepted', runId: 'known-after-exit' })
    expect(store.acceptedRunIds).toEqual(['known-after-exit'])
    expect(api.status).not.toHaveBeenCalled()
    expect(store.tracking).toBe(false)
  })
  it('does not let a late accepted response steal the explicitly selected task', async () => {
    const receipt = deferred<RunAccepted>(), api = createMockApi()
    api.submit = () => receipt.promise
    const original = api.status; api.status = vi.fn(original)
    const store = useWorkspaceStore(createPinia()); store.setApi(api)
    const sending = store.submit(request)
    await store.openRun('synthetic-succeeded')
    receipt.resolve({ run_id: 'known-new-B', status: 'queued' }); await sending; await flushPromises()
    expect(store.activeRun?.run_id).toBe('synthetic-succeeded')
    expect(store.acceptedRunIds).toEqual(['known-new-B'])
    expect(vi.mocked(api.status).mock.calls.map(([id]) => id)).toEqual(['synthetic-succeeded'])
  })
  it('keeps unknown evidence at its old source without blocking a new source', async () => {
    const old = createMockApi(); old.submit = async () => { throw new Error('lost') }
    const store = useWorkspaceStore(createPinia()); store.setApi(old)
    await store.submit(request)
    expect(store.unknownSubmissions).toHaveLength(1)
    const fresh = createMockApi(); fresh.status = async () => { throw new Error('offline') }
    store.setApi(fresh)
    expect(store.unknownSubmissions).toEqual([])
    expect(store.submissionAttempts[0]?.state).toBe('unknown')
    await store.submit(request); await flushPromises()
    expect(store.acceptedRunIds).toEqual(['synthetic-session-1'])
  })
  it('does not use the last historical accepted ID as the new unknown receipt', async () => {
    const api = createMockApi()
    api.status = async () => { throw new Error('offline') }
    const pinia = createPinia(), store = useWorkspaceStore(pinia); store.setApi(api)
    wrapper = mount(TasksView, { global: { plugins: [pinia] } })
    await store.submit(request); await flushPromises()
    expect(wrapper.get('.task-state').text()).toContain('synthetic-session-1')
    api.submit = async () => { throw new TypeError('no receipt') }
    await store.submit(request); await flushPromises()
    expect(store.acceptedRunIds).toEqual(['synthetic-session-1'])
    expect(wrapper.get('.task-state').text()).not.toContain('任务已受理')
    expect(wrapper.get('.task-state').text()).not.toContain('synthetic-session-1')
    expect(wrapper.get('.accepted-ids').text()).toContain('synthetic-session-1')
  })
})
