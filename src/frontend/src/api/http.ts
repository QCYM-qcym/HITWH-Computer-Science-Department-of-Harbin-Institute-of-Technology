import { ApiError, decode, ReadTimeoutError, verifyRunIdentity } from './contract'
import { RejectedSubmissionError, UnknownSubmissionError } from './submission'
import type { ExportKind, Query, Schemas, TrafficApi } from '../types'

type Fetcher = (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>
export function createHttpApi(fetcher: Fetcher = globalThis.fetch.bind(globalThis)): TrafficApi {
  const path = (id: string) => `/api/v1/runs/${encodeURIComponent(id)}`
  const search = (query: Query) => {
    const params = new URLSearchParams()
    for (const [key, value] of Object.entries(query)) if (value !== undefined && value !== '') params.set(key, String(value))
    return params.size ? '?' + params : ''
  }
  async function request<K extends keyof Schemas>(url: string, schema: K, init?: RequestInit, budgetMs?: number): Promise<Schemas[K]> {
    const read = async (options = init) => {
      const response = await fetcher(url, options)
      const body: unknown = await response.json()
      if (!response.ok) { const { error } = decode('ErrorResponse', body); throw new ApiError(error.code, error.message) }
      return decode(schema, body)
    }
    if (budgetMs === undefined) return read()
    const controller = new AbortController()
    const parent = init?.signal
    let timer: ReturnType<typeof setTimeout> | undefined
    let timedOut = false, interrupt!: (error: unknown) => void
    const interrupted = new Promise<never>((_resolve, reject) => { interrupt = reject })
    const onAbort = () => interrupt(timedOut ? new ReadTimeoutError() : new DOMException('结果读取已取消。', 'AbortError'))
    const relayAbort = () => controller.abort()
    controller.signal.addEventListener('abort', onAbort, { once: true })
    if (parent?.aborted) relayAbort()
    else parent?.addEventListener('abort', relayAbort, { once: true })
    try {
      if (controller.signal.aborted) return await interrupted
      timer = setTimeout(() => { timedOut = true; controller.abort() }, budgetMs)
      return await Promise.race([read({ ...init, signal: controller.signal }), interrupted])
    } finally {
      clearTimeout(timer)
      parent?.removeEventListener('abort', relayAbort)
      controller.signal.removeEventListener('abort', onAbort)
    }
  }
  return {
    datasets: () => request('/api/v1/datasets', 'DatasetList'),
    submit: (input) => {
      const checked = decode('RunRequest', input)
      return submitChecked()
      async function submitChecked() {
        let httpStatus: number | undefined
        let phase: 'response' | 'body' | 'contract' = 'response'
        try {
          const response = await fetcher('/api/v1/runs', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(checked) })
          httpStatus = response.status; phase = 'body'
          const body: unknown = await response.json()
          phase = 'contract'
          if (httpStatus === 202) return decode('RunAccepted', body)
          const rejectionCode = ({ 404: 'NOT_FOUND', 409: 'RUN_BUSY', 422: 'VALIDATION_ERROR' } as Record<number, string>)[httpStatus]
          if (rejectionCode) {
            const { error } = decode('ErrorResponse', body)
            if (error.code === rejectionCode) throw new RejectedSubmissionError(error.code, error.message, httpStatus)
          }
          throw new UnknownSubmissionError(httpStatus, phase)
        } catch (error) {
          if (error instanceof RejectedSubmissionError) throw error
          throw new UnknownSubmissionError(httpStatus, phase)
        }
      }
    },
    status: (id, signal) => request(path(id), 'RunStatus', { signal }).then(value => verifyRunIdentity(id, value)),
    series: (id, query, signal) => request(path(id) + '/series' + search(query), 'SeriesPage', { signal }, 30_000).then(value => verifyRunIdentity(id, value)),
    alarms: (id, query, signal) => request(path(id) + '/alarms' + search(query), 'SeriesPage', { signal }, 30_000).then(value => verifyRunIdentity(id, value)),
    evaluation: (id, signal) => request(path(id) + '/evaluation', 'Evaluation', { signal }, 30_000).then(value => verifyRunIdentity(id, value)),
    minute: (id, timestamp) => request(path(id) + '/minutes/' + encodeURIComponent(timestamp), 'MinuteDetail').then(value => verifyRunIdentity(id, value)),
    download: async (id, kind: ExportKind) => {
      if (!['scores', 'metrics', 'config'].includes(kind)) throw new ApiError('VALIDATION_ERROR', '导出类型无效。')
      const response = await fetcher(path(id) + '/exports/' + kind)
      if (!response.ok) { const { error } = decode('ErrorResponse', await response.json()); throw new ApiError(error.code, error.message) }
      return response.blob()
    },
  }
}
