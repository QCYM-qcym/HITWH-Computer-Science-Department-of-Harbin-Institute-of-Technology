import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import createGlobe from 'cobe'
import GlobeScene from '../components/GlobeScene.vue'

vi.mock('cobe', () => ({ default: vi.fn() }))
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks() })
describe('decorative globe lifecycle', () => {
  function graphics(webgl = true) {
    vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(400)
    vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue('test-browser')
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation((type: string) => type !== '2d' && webgl ? {} as RenderingContext : null)
    vi.stubGlobal('requestAnimationFrame', vi.fn(() => 42))
    vi.stubGlobal('cancelAnimationFrame', vi.fn())
  }
  it('keeps a static CSS globe when WebGL creation fails', () => {
    graphics(); vi.mocked(createGlobe).mockImplementation(() => { throw new Error('no WebGL') })
    const app = mount(GlobeScene, { props: { reduceMotion: true } })
    expect(app.find('.globe-fallback').exists()).toBe(true)
    expect(requestAnimationFrame).not.toHaveBeenCalled()
    app.unmount()
  })
  it('keeps the fallback when no WebGL context exists even if COBE would return a no-op', async () => {
    graphics(false)
    const app = mount(GlobeScene, { props: { reduceMotion: true } }); await flushPromises()
    expect(app.find('.globe-fallback').exists()).toBe(true)
    app.unmount()
  })
  it('stops scheduling frames while the document is hidden and resumes when visible', () => {
    graphics(); vi.mocked(createGlobe).mockReturnValue({ destroy: vi.fn(), update: vi.fn() })
    const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(false)
    const app = mount(GlobeScene, { props: { reduceMotion: false } })
    expect(requestAnimationFrame).toHaveBeenCalledOnce()
    hidden.mockReturnValue(true); document.dispatchEvent(new Event('visibilitychange'))
    expect(cancelAnimationFrame).toHaveBeenCalledWith(42)
    expect(requestAnimationFrame).toHaveBeenCalledOnce()
    hidden.mockReturnValue(false); document.dispatchEvent(new Event('visibilitychange'))
    expect(requestAnimationFrame).toHaveBeenCalledTimes(2)
    app.unmount()
  })
  it('caps drawing cadence and passes logical dimensions to COBE rather than multiplying DPR twice', () => {
    graphics(); vi.stubGlobal('devicePixelRatio', 2)
    vi.spyOn(HTMLCanvasElement.prototype, 'clientWidth', 'get').mockReturnValue(400)
    const update = vi.fn(); vi.mocked(createGlobe).mockReturnValue({ destroy: vi.fn(), update })
    let nextFrame: FrameRequestCallback | undefined
    vi.stubGlobal('requestAnimationFrame', vi.fn((callback: FrameRequestCallback) => { nextFrame = callback; return 42 }))
    const app = mount(GlobeScene, { props: { reduceMotion: false } })
    expect(vi.mocked(createGlobe).mock.calls.at(-1)?.[1]).toMatchObject({ width: 400, height: 400, devicePixelRatio: 1.5 })
    const initial = update.mock.calls.length
    nextFrame!(100); expect(update).toHaveBeenCalledTimes(initial + 1)
    nextFrame!(116); expect(update).toHaveBeenCalledTimes(initial + 1)
    nextFrame!(150); expect(update).toHaveBeenCalledTimes(initial + 2)
    app.unmount()
  })
  it('pauses animation, exposes context-loss fallback and destroys graphics on unmount', async () => {
    graphics()
    const destroy = vi.fn(), update = vi.fn()
    vi.mocked(createGlobe).mockReturnValue({ destroy, update })
    const app = mount(GlobeScene, { props: { reduceMotion: false } })
    await flushPromises()
    expect(requestAnimationFrame).toHaveBeenCalledOnce()
    expect(app.find('.globe-fallback').exists()).toBe(false)
    await app.setProps({ reduceMotion: true })
    expect(cancelAnimationFrame).toHaveBeenCalledWith(42)
    await app.get('.globe-canvas').trigger('webglcontextlost')
    expect(app.find('.globe-fallback').exists()).toBe(true)
    app.unmount(); expect(destroy).toHaveBeenCalledOnce()
  })
})
