import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import createGlobe from 'cobe'
import GlobeScene from '../components/GlobeScene.vue'

vi.mock('cobe', () => ({ default: vi.fn() }))
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks() })
describe('decorative globe lifecycle', () => {
  function graphics() {
    vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue('test-browser')
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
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
