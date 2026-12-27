import { describe, expect, it, vi } from 'vitest'
import fixture from '@fixtures/contracts-v1.json'
import { createHttpApi } from '../api/http'
import { decode } from '../api/contract'
import { RejectedSubmissionError, UnknownSubmissionError } from '../api/submission'

const request = decode('RunRequest', fixture.request)
const json = (body: unknown, status: number) => new Response(JSON.stringify(body), { status })
describe('POST receipt evidence at the HTTP boundary', () => {
  it.each([[404, 'NOT_FOUND'], [409, 'RUN_BUSY'], [422, 'VALIDATION_ERROR']] as const)('only validates %i with its paired rejection code', async (status, code) => {
    const fetcher = vi.fn(async () => json({ error: { code, message: 'Public refusal.', details: [] } }, status))
    const failure = await createHttpApi(fetcher).submit(request).catch(error => error)
    expect(failure).toBeInstanceOf(RejectedSubmissionError)
    expect(failure).toMatchObject({ httpStatus: status, code, message: 'Public refusal.' })
    expect(fetcher).toHaveBeenCalledTimes(1)
  })
  it.each([
    [202, 'body', () => new Response('not-json /private/no-display', { status: 202 })],
    [409, 'body', () => new Response('Traceback /private/no-display', { status: 409 })],
    [422, 'contract', () => json({}, 422)],
    [404, 'contract', () => json({ error: { code: 'RUN_BUSY', message: '/private/no-display', details: [] } }, 404)],
    [500, 'contract', () => json({ error: { code: 'EXECUTION_FAILED', message: '/private/no-display', details: [] } }, 500)],
    [200, 'contract', () => json({ run_id: 'untrusted-id', status: 'queued' }, 200)],
  ] as const)('retains observed %i and %s evidence without a trusted rejection', async (httpStatus, phase, response) => {
    const fetcher = vi.fn(async () => response())
    const failure = await createHttpApi(fetcher).submit(request).catch(error => error)
    expect(failure).toBeInstanceOf(UnknownSubmissionError)
    expect(failure).toMatchObject({ httpStatus, phase, message: '提交受理结果未确认。' })
    expect(fetcher).toHaveBeenCalledTimes(1)
  })
  it('distinguishes absence of headers from a damaged received response', async () => {
    const failure = await createHttpApi(async () => { throw new TypeError('/private/transport') }).submit(request).catch(error => error)
    expect(failure).toBeInstanceOf(UnknownSubmissionError)
    expect(failure).toMatchObject({ httpStatus: undefined, phase: 'response', message: '提交受理结果未确认。' })
  })
})
