import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import OverviewTrend from '../components/OverviewTrend.vue'
import ReplayChart from '../components/ReplayChart.vue'
import { demoDay } from '../components/overview'

const engine = vi.hoisted(() => {
  const chart = { setOption: vi.fn(), resize: vi.fn(), dispose: vi.fn(), off: vi.fn(), on: vi.fn() }
  return { chart, init: vi.fn(() => chart), use: vi.fn() }
})
vi.mock('echarts/core', () => ({ init: engine.init, use: engine.use }))
let notify: ResizeObserverCallback, disconnect: ReturnType<typeof vi.fn>, width: number
const frames = new Map<number, FrameRequestCallback>()
let sequence = 0
function fire() { notify([], {} as ResizeObserver) }
function paint() { const callbacks = [...frames.values()]; frames.clear(); callbacks.forEach(callback => callback(0)) }
beforeEach(() => {
  width = 700; frames.clear(); sequence = 0
  Object.values(engine.chart).forEach(fn => fn.mockClear()); engine.init.mockClear()
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => width)
  vi.stubGlobal('ResizeObserver', class {
    disconnect = vi.fn()
    observe = vi.fn()
    constructor(callback: ResizeObserverCallback) { notify = callback; disconnect = this.disconnect }
  })
  vi.stubGlobal('requestAnimationFrame', vi.fn((callback: FrameRequestCallback) => { frames.set(++sequence, callback); return sequence }))
  vi.stubGlobal('cancelAnimationFrame', vi.fn((id: number) => frames.delete(id)))
})
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks() })

for (const [name, component, props] of [
  ['overview', OverviewTrend, { points: demoDay.slice(0, 3), demo: true }],
  ['replay', ReplayChart, { points: demoDay.slice(0, 3), budget: 300 }],
] as const) {
  describe(`${name} chart sizing`, () => {
    it('coalesces observer notifications after paint without resetting existing chart options', () => {
      const view = mount(component, { props })
      expect(engine.chart.setOption).toHaveBeenCalledTimes(1)
      fire(); fire()
      expect(engine.chart.resize).not.toHaveBeenCalled()
      expect(frames.size).toBe(1)
      paint()
      expect(engine.chart.resize).toHaveBeenCalledTimes(1)
      expect(engine.chart.setOption).toHaveBeenCalledTimes(1)
      view.unmount()
    })
    it('cancels a pending size update before disposing the chart', () => {
      const view = mount(component, { props })
      fire(); expect(frames.size).toBe(1)
      view.unmount(); paint()
      expect(frames.size).toBe(0)
      expect(engine.chart.resize).not.toHaveBeenCalled()
      expect(disconnect).toHaveBeenCalledOnce()
      expect(engine.chart.dispose).toHaveBeenCalledOnce()
    })
    it('waits for a measurable container before initializing a hidden chart', () => {
      width = 0
      const view = mount(component, { props })
      expect(engine.init).not.toHaveBeenCalled()
      width = 700; fire()
      expect(engine.init).not.toHaveBeenCalled()
      paint()
      expect(engine.init).toHaveBeenCalledOnce()
      expect(engine.chart.setOption).toHaveBeenCalledOnce()
      view.unmount()
    })
  })
}
