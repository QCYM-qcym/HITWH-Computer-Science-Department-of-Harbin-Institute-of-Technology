import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as echarts from 'echarts/core'
import OverviewTrend from '../components/OverviewTrend.vue'
import { createMockApi } from '../api/mock'
import type { SeriesPoint } from '../types'

describe('overview task time axis', () => {
  beforeEach(() => {
    vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(1000)
    vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(226)
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({ measureText: (text: string) => ({ width: text.length * 7 }) } as unknown as CanvasRenderingContext2D)
  })
  afterEach(() => { vi.restoreAllMocks() })
  const draw = (points: SeriesPoint[]) => mount(OverviewTrend, { props: { points, demo: false }, attachTo: document.body })

  it('renders four minute ticks without repeated HH:mm labels', async () => {
    const points = (await createMockApi().series('synthetic-succeeded', {})).items
    const app = draw(points)
    try {
      const labels = app.findAll('svg text').map(x => x.text()).filter(text => /^\d{2}:\d{2}$/.test(text))
      expect(labels).toEqual(['00:00', '00:01', '00:02', '00:03'])
      expect(new Set(labels).size).toBe(labels.length)
    } finally { app.unmount() }
  })

  it('preserves a single real zero and all-null flow without fabricated values', async () => {
    const base = (await createMockApi().series('synthetic-succeeded', {})).items[1]!
    for (const flow of [0, null]) {
      const app = draw([{ ...base, flow_count: flow }])
      try {
        const option = echarts.getInstanceByDom(app.get('.overview-chart').element as HTMLElement)!.getOption() as { series: { data: unknown[]; connectNulls: boolean }[] }
        expect(option.series[0]!.data).toEqual([[base.timestamp, flow]])
        expect(option.series[0]!.connectNulls).toBe(false)
      } finally { app.unmount() }
    }
  })

  it('keeps explicit nulls and inserts a break at missing minutes', async () => {
    const points = (await createMockApi().series('synthetic-succeeded', {})).items
    const app = draw([points[0]!, points[1]!, points[3]!])
    try {
      const option = echarts.getInstanceByDom(app.get('.overview-chart').element as HTMLElement)!.getOption() as { series: { data: unknown[]; connectNulls: boolean }[] }
      expect(option.series[0]!.data).toEqual([[points[0]!.timestamp, null], [points[1]!.timestamp, 20], ['2026-01-01T00:02:00.000Z', null], [points[3]!.timestamp, 10]])
      expect(option.series[0]!.connectNulls).toBe(false)
    } finally { app.unmount() }
  })
})
