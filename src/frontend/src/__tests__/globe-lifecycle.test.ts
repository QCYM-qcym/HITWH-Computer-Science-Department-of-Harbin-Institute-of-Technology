import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import GlobeScene from '../components/GlobeScene.vue'

const cobe = vi.hoisted(() => ({ update: vi.fn(), destroy: vi.fn(), create: vi.fn() }))
vi.mock('cobe', () => ({ default: cobe.create }))
let hidden: boolean, measured: boolean, gl: boolean, twoD: boolean
let intersectionCallback: IntersectionObserverCallback, resizeCallback: ResizeObserverCallback
let disconnectIntersection: ReturnType<typeof vi.fn>, disconnectResize: ReturnType<typeof vi.fn>
let frames: Map<number, FrameRequestCallback>, sequence: number
let context: Record<string, ReturnType<typeof vi.fn>>
function tick(time = 40) { const pending = [...frames.values()]; frames.clear(); pending.forEach(fn => fn(time)) }
function visible(value: boolean) { intersectionCallback([{ isIntersecting: value } as IntersectionObserverEntry], {} as IntersectionObserver) }
beforeEach(() => {
  hidden = false; measured = true; gl = true; twoD = true; frames = new Map(); sequence = 0
  cobe.update.mockClear(); cobe.destroy.mockClear(); cobe.create.mockReset(); cobe.create.mockReturnValue(cobe)
  vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue('Chromium test renderer')
  vi.spyOn(document, 'hidden', 'get').mockImplementation(() => hidden)
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(function (this: HTMLElement) { return measured ? this.classList.contains('globe-canvas') ? 640 : 1288 : 0 })
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(312)
  vi.stubGlobal('devicePixelRatio', 2)
  const gradient = { addColorStop: vi.fn() }
  context = Object.fromEntries(['clearRect', 'setTransform', 'beginPath', 'closePath', 'moveTo', 'lineTo', 'stroke', 'arc', 'fill'].map(name => [name, vi.fn()]))
  context.createLinearGradient = vi.fn(() => gradient)
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation((kind: string) => (kind === '2d' ? twoD ? context : null : gl ? {} : null) as never)
  vi.stubGlobal('requestAnimationFrame', vi.fn((fn: FrameRequestCallback) => { frames.set(++sequence, fn); return sequence }))
  vi.stubGlobal('cancelAnimationFrame', vi.fn((id: number) => frames.delete(id)))
  vi.stubGlobal('ResizeObserver', class {
    disconnect = vi.fn(); observe = vi.fn()
    constructor(callback: ResizeObserverCallback) { resizeCallback = callback; disconnectResize = this.disconnect }
  })
  vi.stubGlobal('IntersectionObserver', class {
    disconnect = vi.fn(); observe = vi.fn()
    constructor(callback: IntersectionObserverCallback) { intersectionCallback = callback; disconnectIntersection = this.disconnect }
  })
})
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('decorative globe lifecycle', () => {
  it('keeps logical COBE dimensions, bounded DPR and a bounded particle budget', () => {
    const view = mount(GlobeScene, { props: { reduceMotion: false } })
    expect(cobe.create).toHaveBeenCalledWith(expect.any(HTMLCanvasElement), expect.objectContaining({ width: 640, height: 640, devicePixelRatio: 1.5, markers: [] }))
    expect(view.get('.particle-canvas').attributes('width')).toBe('1932')
    expect(context.arc!.mock.calls.length).toBeLessThan(9000) // initial resize + start paints
    expect(context.arc!.mock.calls.every(args => args.slice(0, 3).every(Number.isFinite))).toBe(true)
    expect(frames.size).toBe(1)
    view.unmount()
  })
  it('pauses for reduced motion, visibility and offscreen state with only one loop on resume', async () => {
    const view = mount(GlobeScene, { props: { reduceMotion: false } })
    await view.setProps({ reduceMotion: true }); expect(frames.size).toBe(0)
    await view.setProps({ reduceMotion: false }); expect(frames.size).toBe(1)
    hidden = true; document.dispatchEvent(new Event('visibilitychange')); expect(frames.size).toBe(0)
    hidden = false; document.dispatchEvent(new Event('visibilitychange')); expect(frames.size).toBe(1)
    visible(false); expect(frames.size).toBe(0)
    visible(true); visible(true); expect(frames.size).toBe(1)
    view.unmount()
  })
  it('does not restart from late observers or an already queued callback after unmount', () => {
    const view = mount(GlobeScene, { props: { reduceMotion: false } })
    const queued = [...frames.values()][0]!
    view.unmount(); expect(frames.size).toBe(0)
    visible(true); resizeCallback([], {} as ResizeObserver); queued(100)
    expect(frames.size).toBe(0)
    expect(disconnectIntersection).toHaveBeenCalledOnce(); expect(disconnectResize).toHaveBeenCalledOnce()
    expect(cobe.destroy).toHaveBeenCalledOnce()
  })
  it('does not paint or restart a resize callback already delivered before unmount', () => {
    const view = mount(GlobeScene, { props: { reduceMotion: true } })
    resizeCallback([], {} as ResizeObserver)
    const queuedResize = [...frames.values()][0]!
    view.unmount()
    const paints = context.clearRect!.mock.calls.length
    queuedResize(100)
    expect(context.clearRect).toHaveBeenCalledTimes(paints)
    expect(frames.size).toBe(0)
  })
  it('keeps the pause frame stable instead of advancing phase on repeated observer events', () => {
    const view = mount(GlobeScene, { props: { reduceMotion: true } })
    const initialPhi = cobe.create.mock.calls[0]![1].phi
    visible(true); resizeCallback([], {} as ResizeObserver); tick()
    expect(cobe.update.mock.calls.every(([value]) => value.phi === undefined || value.phi === initialPhi)).toBe(true)
    expect(frames.size).toBe(0)
    view.unmount()
  })
  it('retains animated 2D particles when WebGL is unavailable', () => {
    gl = false
    const view = mount(GlobeScene, { props: { reduceMotion: false } })
    expect(cobe.create).not.toHaveBeenCalled(); expect(view.find('.globe-fallback').exists()).toBe(true)
    const before = context.clearRect!.mock.calls.length
    tick(); expect(context.clearRect!.mock.calls.length).toBeGreaterThan(before)
    expect(frames.size).toBe(1)
    view.unmount()
  })
  it('uses the static fallback without an empty animation loop when both renderers fail', () => {
    gl = false; twoD = false
    const view = mount(GlobeScene, { props: { reduceMotion: false } })
    expect(view.find('.globe-fallback').exists()).toBe(true)
    expect(frames.size).toBe(0)
    view.unmount()
  })
  it('destroys a lost WebGL context once and continues the 2D fallback', async () => {
    const view = mount(GlobeScene, { props: { reduceMotion: false } })
    const lost = new Event('webglcontextlost', { cancelable: true })
    view.get('.globe-canvas').element.dispatchEvent(lost); await view.vm.$nextTick()
    expect(lost.defaultPrevented).toBe(true); expect(cobe.destroy).toHaveBeenCalledOnce()
    expect(view.find('.globe-fallback').exists()).toBe(true); expect(frames.size).toBe(1)
    view.unmount(); expect(cobe.destroy).toHaveBeenCalledOnce()
  })
  it('starts when an initially unmeasured container becomes visible', () => {
    measured = false
    const view = mount(GlobeScene, { props: { reduceMotion: false } })
    expect(frames.size).toBe(0)
    measured = true; resizeCallback([], {} as ResizeObserver); tick()
    expect(frames.size).toBe(1)
    view.unmount()
  })
})
