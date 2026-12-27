import { afterEach, describe, expect, it, vi } from 'vitest'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { nextTick } from 'vue'
import App from '../App.vue'
import { useWorkspaceStore } from '../stores/workspace'
import fixture from '@fixtures/contracts-v1.json'

// No worker, database, backend, model, socket or real fetch is used here.
// Synthetic IDs only. Adapted from the independently supplied W2 receipt replay; no task executes.
const LOST_ID = 'synthetic-lost-receipt-A'
const NEW_ID = 'synthetic-new-receipt-B'
const OLD_ID = 'replay-old-A'
const UNTRUSTED = 'SYNTHETIC_UNTRUSTED_BODY /private/no-display Traceback'
const COPY = {
  unknown: /受理.*(?:未确认|未知)|提交.*(?:未确认|未知)/,
  possible: /可能.*(?:创建|受理)/,
  noRecovery: /(?:无法|不能|不提供).*(?:找回|编号)/,
  noRepeat: /(?:请勿|不要|不能|避免).*重.*提交/,
  manual: /仍.*新建|另行.*新建|新建.*可能重复|确认.*新建/,
  recover: /重试状态查询|按此编号|恢复追踪/,
  rejected: /未受理|拒绝/,
}
type PostReply = () => Response | Promise<Response>
let wrapper: VueWrapper | undefined
let unexpected: string[] = []
let protocolProblems: string[] = []
let postRequests: { body: unknown; headers: string[] }[] = []

function example(schema: string, status?: string) {
  const row = fixture.responses.find(row => row.schema === schema && (!status || ('status' in row.body && row.body.status === status)))
  if (!row) throw new Error('Missing handwritten fixture schema: ' + schema)
  return structuredClone(row.body) as Record<string, unknown>
}
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
const accepted = () => json({ run_id: NEW_ID, status: 'queued' }, 202)
const lost = () => Promise.reject(new TypeError('synthetic connection closed after R9 server admission'))
const refusal = (status: number, code: string, message: string) => () => json({ error: { code, message, details: [] } }, status)
const BUSY = 'An active task already exists.'
const INVALID = 'The request is invalid for the registered configuration.'

async function settle() {
  await vi.dynamicImportSettled()
  await flushPromises()
  await nextTick()
  await flushPromises()
}

async function setup(plan: PostReply[], failFirstStatus = false) {
  unexpected = []
  protocolProblems = []; postRequests = []
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  vi.stubEnv('VITE_API_MODE', 'http')
  const calls: { method: string; url: string; body?: unknown }[] = []
  let remainingStatusFailure = failFirstStatus
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input), method = init?.method ?? 'GET'
    let body: unknown
    try { body = init?.body ? JSON.parse(String(init.body)) : undefined }
    catch { protocolProblems.push('Request JSON could not be parsed') }
    calls.push({ method, url, body })
    if (method === 'POST' && url === '/api/v1/runs') {
      let headers: string[] = []
      try { headers = [...new Headers(init?.headers).keys()] }
      catch { protocolProblems.push('Request headers could not be inspected') }
      // Assertions belong in afterEach: application catch must not swallow them.
      postRequests.push({ body, headers })
      const reply = plan.shift()
      if (reply) return reply()
    }
    if (method === 'GET' && url === '/api/v1/datasets') return json(example('DatasetList'))
    for (const id of [OLD_ID, NEW_ID]) {
      if (method !== 'GET') continue
      const base = '/api/v1/runs/' + id
      if (url === base) {
        if (id === NEW_ID && remainingStatusFailure) { remainingStatusFailure = false; throw new TypeError('synthetic first status read failed') }
        return json({ ...example('RunStatus', 'succeeded'), run_id: id })
      }
      if (url.startsWith(base + '/series?')) return json({ ...example('SeriesPage'), run_id: id })
      if (url.startsWith(base + '/alarms?')) {
        const page = example('SeriesPage')
        const items = (page.items as { valid: boolean; alarm: boolean | null }[]).filter(point => point.valid && point.alarm === true)
        return json({ ...page, run_id: id, items, total: items.length })
      }
      if (url === base + '/evaluation') return json({ ...example('Evaluation'), run_id: id })
    }
    unexpected.push(method + ' ' + url)
    throw new Error('Offline replay refused an unplanned request')
  }))
  const pinia = createPinia(), store = useWorkspaceStore(pinia)
  expect(store.mode).toBe('http')
  wrapper = mount(App, { global: { plugins: [pinia], stubs: { GlobeScene: true } }, attachTo: document.body })
  await wrapper.get('[data-nav="tasks"]').trigger('click')
  await settle()
  expect(wrapper.text()).toContain('新建检测任务')
  const posts = () => calls.filter(call => call.method === 'POST')
  return { store, calls, posts }
}

function exposed(element: Element) {
  for (let node: Element | null = element; node; node = node.parentElement) {
    if (node.hasAttribute('hidden') || node.hasAttribute('inert') || node.getAttribute('aria-hidden') === 'true') return false
    const style = window.getComputedStyle(node)
    if (style.display === 'none' || style.visibility === 'hidden' || style.visibility === 'collapse') return false
  }
  return true
}
function visibleText(root: Element = wrapper!.element) {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), chunks: string[] = []
  while (walker.nextNode()) if (walker.currentNode.parentElement && exposed(walker.currentNode.parentElement)) chunks.push(walker.currentNode.textContent ?? '')
  return chunks.join(' ').replace(/\s+/g, ' ')
}
function button(pattern: RegExp) {
  const matches = wrapper!.findAll('button').filter(candidate => exposed(candidate.element) && pattern.test(candidate.text()))
  expect(matches.length, 'Exactly one visible semantic action is required: ' + pattern).toBe(1)
  return matches[0]!
}
async function ordinarySubmit() {
  const action = button(/^提交检测任务/)
  expect(action.attributes('disabled')).toBeUndefined()
  await action.trigger('click')
  await settle()
}
function unknownVisible() {
  const text = visibleText()
  expect(text).toMatch(COPY.unknown)
  expect(text).toMatch(COPY.possible)
  expect(text).toMatch(COPY.noRecovery)
  expect(text).toMatch(COPY.noRepeat)
  expect(text).not.toMatch(/SYNTHETIC_UNTRUSTED_BODY|\/private\/|Traceback/)
  expect(text).not.toContain('提交未发生')
  expect(text).not.toContain('新任务已恢复')
  const ordinary = wrapper!.findAll('button').filter(candidate => exposed(candidate.element) && /^提交检测任务/.test(candidate.text()))
  expect(ordinary.length).toBeLessThanOrEqual(1)
  if (ordinary.length) expect(ordinary[0]!.attributes('disabled')).toBeDefined()
}
async function explicitNewSubmission(posts: () => unknown[]) {
  const before = posts().length
  const action = button(COPY.manual)
  expect(visibleText()).toMatch(/可能.*重复|重复执行/)
  expect(action.attributes('disabled')).toBeUndefined()
  await action.trigger('click')
  await settle()
  if (posts().length === before) {
    const dialog = wrapper!.findAll('[role="dialog"],[role="alertdialog"]').find(candidate => exposed(candidate.element))
    expect(dialog, 'A second explicit click is only allowed in a visible risk-confirmation dialog').toBeDefined()
    expect(visibleText(dialog!.element)).toMatch(/可能.*重复|重复执行/)
    const confirm = button(COPY.manual)
    expect(dialog!.element.contains(confirm.element)).toBe(true)
    expect(confirm.attributes('disabled')).toBeUndefined()
    await confirm.trigger('click'); await settle()
  }
  expect(posts()).toHaveLength(before + 1)
}
async function queryKnownId(id: string) {
  const query = wrapper!.findAll('form').find(form => form.text().includes('任务编号'))
  expect(query, 'Use the public existing-ID form').toBeDefined()
  await query!.get('input').setValue(id)
  await query!.trigger('submit')
  await settle()
}
async function noAutomaticPost(posts: () => unknown[], count: number) {
  await vi.advanceTimersByTimeAsync(60_000)
  await settle()
  expect(posts()).toHaveLength(count)
}

afterEach(() => {
  wrapper?.unmount(); wrapper = undefined
  document.body.innerHTML = ''
  vi.useRealTimers(); vi.unstubAllGlobals(); vi.unstubAllEnvs()
  expect(unexpected, 'Application catches must not hide unexpected/offline requests').toEqual([])
  expect(protocolProblems).toEqual([])
  for (const post of postRequests) {
    expect(post.body).toEqual(fixture.request)
    expect(post.headers.some(key => /idempot|attempt|intent/.test(key))).toBe(false)
  }
})

describe('offline submission receipt replay from R9', () => {
  it('R11 lost 202 shows unknown without inventing an ID or repeating POST', async () => {
    const { store, posts } = await setup([lost])
    await ordinarySubmit()
    expect(posts()).toHaveLength(1)
    expect(store.acceptedRunIds).toEqual([])
    expect(store.activeRun).toBeNull()
    expect(store.runs).toEqual([])
    unknownVisible()
    expect(wrapper!.text()).not.toContain(LOST_ID)
    await noAutomaticPost(posts, 1)
  })

  it('known accepted ID remains recoverable using GET only after its first status read fails', async () => {
    const { store, calls, posts } = await setup([accepted], true)
    await ordinarySubmit()
    expect(store.acceptedRunIds).toContain(NEW_ID)
    expect(wrapper!.text()).toContain(NEW_ID)
    expect(wrapper!.text()).toMatch(/已受理|受理编号/)
    await button(COPY.recover).trigger('click'); await settle()
    expect(store.activeRun?.run_id).toBe(NEW_ID)
    for (const result of [store.series, store.alarms, store.evaluation]) expect(result?.run_id).toBe(NEW_ID)
    expect(calls.filter(call => call.method === 'GET' && call.url === '/api/v1/runs/' + NEW_ID).length).toBeGreaterThanOrEqual(2)
    await noAutomaticPost(posts, 1)
  })

  it.each([[409, 'RUN_BUSY', BUSY], [422, 'VALIDATION_ERROR', INVALID]] as const)('validated %i refusal has no fabricated task ID', async (status, code, message) => {
    const { store, posts } = await setup([refusal(status, code, message)])
    await ordinarySubmit()
    expect(visibleText()).toContain(message)
    expect(visibleText()).toMatch(COPY.rejected)
    expect(store.acceptedRunIds).toEqual([])
    expect(store.activeRun).toBeNull()
    expect(store.runs).toEqual([])
    expect(wrapper!.text()).not.toContain(LOST_ID)
    await noAutomaticPost(posts, 1)
  })

  const incomplete: [string, PostReply][] = [
    ['unreadable 202 body', () => { const response = json({}, 202); response.json = async () => { throw new TypeError(UNTRUSTED) }; return response }],
    ['invalid JSON', () => new Response(UNTRUSTED, { status: 202 })],
    ['missing run_id', () => json({ status: 'queued' }, 202)],
    ['unsafe identifier', () => json({ run_id: '/private/not-a-trusted-id', status: 'queued' }, 202)],
    ['unreadable 409 error', () => new Response(UNTRUSTED, { status: 409 })],
    ['unvalidated 422 envelope', () => json({}, 422)],
    ['generic 500', refusal(500, 'EXECUTION_FAILED', 'Task execution or artifact validation failed.')],
    ['status/code mismatch', refusal(409, 'VALIDATION_ERROR', INVALID)],
    ['unexpected success status', () => json({ run_id: NEW_ID, status: 'queued' }, 200)],
  ]
  it.each(incomplete)('%s stays unknown under the W0 decision', async (_label, reply) => {
    const { store, posts } = await setup([reply])
    await ordinarySubmit(); unknownVisible()
    expect(store.acceptedRunIds).toEqual([])
    expect(store.activeRun).toBeNull()
    expect(store.runs).toEqual([])
    expect(wrapper!.text()).not.toContain('/private/not-a-trusted-id')
    await noAutomaticPost(posts, 1)
  })

  it('an older visible task cannot impersonate the new unknown submission', async () => {
    const { store, posts } = await setup([lost])
    await queryKnownId(OLD_ID)
    expect(store.activeRun?.run_id).toBe(OLD_ID)
    await ordinarySubmit(); unknownVisible()
    expect(store.activeRun?.run_id).toBe(OLD_ID)
    expect(store.acceptedRunIds).not.toContain(NEW_ID)
    expect(wrapper!.text()).not.toContain(LOST_ID)
    await queryKnownId(OLD_ID)
    unknownVisible()
    expect(store.runs.map(run => run.run_id)).toEqual([OLD_ID])
    await noAutomaticPost(posts, 1)
  })

  it('R9 202-lost then 409 then new B requires two explicit risk actions', async () => {
    const { store, posts } = await setup([lost, refusal(409, 'RUN_BUSY', BUSY), accepted])
    await ordinarySubmit(); unknownVisible(); await noAutomaticPost(posts, 1)
    await explicitNewSubmission(posts)
    expect(posts()).toHaveLength(2)
    expect(visibleText()).toContain(BUSY)
    expect(visibleText()).toMatch(COPY.rejected)
    unknownVisible(); await noAutomaticPost(posts, 2)
    await explicitNewSubmission(posts)
    expect(posts()).toHaveLength(3)
    expect(store.acceptedRunIds).toContain(NEW_ID)
    expect(store.acceptedRunIds).not.toContain(LOST_ID)
    expect(wrapper!.text()).toContain(NEW_ID)
    unknownVisible()
    expect(store.runs.map(run => run.run_id)).toEqual([NEW_ID])
    expect(wrapper!.text()).not.toContain('原任务已恢复')
    await noAutomaticPost(posts, 3)
  })
})
