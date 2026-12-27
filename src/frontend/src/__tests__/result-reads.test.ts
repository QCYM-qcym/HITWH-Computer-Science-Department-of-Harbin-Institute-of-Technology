import { afterEach, describe, expect, it, vi } from 'vitest'
import { createHttpApi } from '../api/http'
import { publicError } from '../api/contract'
import fixture from '@fixtures/contracts-v1.json'

afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); vi.unstubAllGlobals() })

describe('bounded HTTP result reads', () => {
  it('does not start a fetch for an already cancelled read', async () => {
    const caller = new AbortController(); caller.abort()
    const fetcher = vi.fn<typeof fetch>()
    await expect(createHttpApi(fetcher).evaluation('synthetic-run', caller.signal)).rejects.toMatchObject({ name: 'AbortError' })
    expect(fetcher).not.toHaveBeenCalled()
  })
  it('releases its timer and caller subscription after a successful read', async () => {
    vi.useFakeTimers()
    const caller = new AbortController()
    let signal: AbortSignal | null | undefined
    const api = createHttpApi(async (_url, init) => { signal = init?.signal; return new Response(JSON.stringify(fixture.responses.find(item => item.schema === 'Evaluation')!.body)) })
    const result = await api.evaluation('synthetic-run', caller.signal)
    expect(result.metrics).toMatchObject({ tp: 0, fp: 1, tn: 1, fn: 1 })
    caller.abort(); await vi.advanceTimersByTimeAsync(60_000)
    expect(signal?.aborted).toBe(false)
    expect(vi.getTimerCount()).toBe(0)
  })
  it('uses one budget across delayed headers and body consumption', async () => {
    vi.useFakeTimers()
    let bodyController!: ReadableStreamDefaultController<Uint8Array>
    const body = new ReadableStream<Uint8Array>({ start(controller) { bodyController = controller } })
    const api = createHttpApi(() => new Promise(resolve => { setTimeout(() => resolve(new Response(body)), 20_000) }))
    let outcome: string | undefined
    const reading = api.series('synthetic-run', {}).catch(error => { outcome = publicError(error) })
    try {
      await vi.advanceTimersByTimeAsync(29_999); expect(outcome).toBeUndefined()
      await vi.advanceTimersByTimeAsync(1); expect(outcome).toBe('结果读取超时，请重试读取。')
    } finally { bodyController.close(); await reading }
  })
  it('cancels a body already being consumed without exposing an internal reason', async () => {
    vi.useFakeTimers()
    const caller = new AbortController()
    let bodyController!: ReadableStreamDefaultController<Uint8Array>
    const body = new ReadableStream<Uint8Array>({ start(controller) { bodyController = controller } })
    const api = createHttpApi(async () => new Response(body))
    let outcome: string | undefined
    const reading = api.evaluation('synthetic-run', caller.signal).catch(error => { outcome = error.name })
    try {
      await vi.advanceTimersByTimeAsync(0); caller.abort('private diagnostic'); await vi.advanceTimersByTimeAsync(0)
      expect(outcome).toBe('AbortError')
    } finally { bodyController.close(); await reading }
  })
  it('settles a stalled series body within the 30-second client read budget', async () => {
    vi.useFakeTimers()
    let bodyController!: ReadableStreamDefaultController<Uint8Array>
    const body = new ReadableStream<Uint8Array>({ start(controller) { bodyController = controller; controller.enqueue(new TextEncoder().encode('{')) } })
    let signal: AbortSignal | null | undefined
    const api = createHttpApi(async (_url, init) => { signal = init?.signal; return new Response(body) })
    let outcome: string | undefined
    const reading = api.series('synthetic-succeeded', { page: 1, page_size: 100 }).then(() => { outcome = 'unexpected success' }, error => { outcome = publicError(error) })
    try {
      await vi.advanceTimersByTimeAsync(29_999)
      expect(outcome).toBeUndefined()
      await vi.advanceTimersByTimeAsync(1)
      expect(outcome).toBe('结果读取超时，请重试读取。')
      expect(signal?.aborted).toBe(true)
    } finally { bodyController.close(); await reading }
  })
  for (const method of ['alarms', 'evaluation'] as const) {
    it(`settles a stalled ${method} fetch within the same read budget`, async () => {
      vi.useFakeTimers()
      let release!: (response: Response) => void, signal: AbortSignal | null | undefined
      const api = createHttpApi((_url, init) => { signal = init?.signal; return new Promise(resolve => { release = resolve }) })
      let outcome: string | undefined
      const pending = (method === 'alarms' ? api.alarms('synthetic-succeeded', {}) : api.evaluation('synthetic-succeeded'))
        .then(() => { outcome = 'unexpected success' }, error => { outcome = publicError(error) })
      try {
        await vi.advanceTimersByTimeAsync(30_000)
        expect(outcome).toBe('结果读取超时，请重试读取。')
        expect(signal?.aborted).toBe(true)
      } finally {
        const schema = method === 'alarms' ? 'SeriesPage' : 'Evaluation'
        release(new Response(JSON.stringify(fixture.responses.find(item => item.schema === schema)!.body)))
        await pending
      }
    })
  }
  for (const method of ['series', 'alarms', 'evaluation'] as const) {
    it(`cancels a pending ${method} read when its caller cancels`, async () => {
      vi.useFakeTimers()
      const caller = new AbortController()
      let release!: (response: Response) => void, signal: AbortSignal | null | undefined
      const api = createHttpApi((_url, init) => { signal = init?.signal; return new Promise(resolve => { release = resolve }) })
      let outcome: string | undefined
      const pending = (method === 'evaluation' ? api.evaluation('synthetic-run', caller.signal) : api[method]('synthetic-run', {}, caller.signal))
        .then(() => { outcome = 'unexpected success' }, error => { outcome = error.name })
      try {
        await vi.advanceTimersByTimeAsync(0)
        caller.abort(); await vi.advanceTimersByTimeAsync(0)
        expect(outcome).toBe('AbortError')
        expect(signal?.aborted).toBe(true)
      } finally {
        release(new Response(JSON.stringify(fixture.responses.find(item => item.schema === (method === 'evaluation' ? 'Evaluation' : 'SeriesPage'))!.body)))
        await pending
      }
    })
  }
})
