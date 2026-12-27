import { describe, expect, it } from 'vitest'
import fixture from '@fixtures/contracts-v1.json'
import { createHttpApi } from '../api/http'
import { ContractError, publicError } from '../api/contract'

describe('HTTP task response identity', () => {
  for (const method of ['status', 'series', 'alarms', 'evaluation', 'minute'] as const) {
    it(`rejects a schema-valid ${method} response belonging to another task`, async () => {
      const schema = method === 'status' ? 'RunStatus' : method === 'evaluation' ? 'Evaluation' : method === 'minute' ? 'MinuteDetail' : 'SeriesPage'
      const body = { ...fixture.responses.find(item => item.schema === schema)!.body, run_id: 'response-B' }
      const api = createHttpApi(async () => new Response(JSON.stringify(body)))
      const read = method === 'minute' ? api.minute('request-A', '2026-01-01T00:01:00Z') : method === 'series' || method === 'alarms' ? api[method]('request-A', {}) : api[method]('request-A')
      const error = await read.then(() => null, error => error)
      expect(error).toBeInstanceOf(ContractError)
      expect(publicError(error)).toBe('接口响应不符合契约 v1，请检查服务版本。')
    })
  }
})
