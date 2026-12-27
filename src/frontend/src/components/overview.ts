import type { SeriesPoint } from '../types'

// Decorative, deterministic day. Never passed to the API, workspace store or exports.
const alarmMinutes = new Set([225, 230, 236, 240, 720, 732, 778, 784, 790, 1212, 1218, 1225])
export const demoDay: SeriesPoint[] = Array.from({ length: 1440 }, (_, i) => {
  const valid = !(i < 30 || (i >= 930 && i < 954))
  const hash = Math.sin(i * 127.1 + 311.7) * 43758.5453
  const noise = (hash - Math.floor(hash) - .5) * 70 + Math.sin(i * .67) * 14 + Math.cos(i * .13) * 11
  const peak = (at: number, width: number, height: number) => height * Math.exp(-(((i - at) / width) ** 2))
  const burst = 1 + .6 * Math.sin(i * .71) + .35 * Math.cos(i * 1.37)
  const flow = Math.round(150 + noise + 22 * Math.sin(i / 160) + peak(235, 40, 125) * burst + peak(237, 4, 350) + peak(720, 5, 240) + peak(780, 26, 110) * burst + peak(783, 4, 360) + peak(1218, 40, 135) * burst + peak(1219, 4, 310))
  return { timestamp: new Date(Date.UTC(2026, 0, 1, 0, i)).toISOString(), flow_count: flow,
    valid, invalid_reason: valid ? null : 'gap', score: null, threshold: null,
    alarm: valid ? alarmMinutes.has(i) : null }
})

export function pageCounts(points: SeriesPoint[] | null) {
  return { minutes: points?.length ?? null, valid: points?.filter(p => p.valid).length ?? null,
    alarms: points?.filter(p => p.alarm === true).length ?? null }
}
