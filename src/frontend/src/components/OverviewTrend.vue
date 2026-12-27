<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts/core'
import { LineChart, ScatterChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { SVGRenderer } from 'echarts/renderers'
import { chartData } from './chart-data'
import type { SeriesPoint } from '../types'
echarts.use([LineChart, ScatterChart, GridComponent, TooltipComponent, SVGRenderer])
const props = defineProps<{ points: SeriesPoint[]; demo: boolean }>()
const element = ref<HTMLDivElement>()
let chart: echarts.ECharts | undefined, observer: ResizeObserver | undefined, resizeFrame: number | undefined
function draw() {
  if (!element.value?.clientWidth) return
  chart ??= echarts.init(element.value, undefined, { renderer: 'svg' })
  const data = chartData(props.points, 480)
  chart.setOption({ animation: false, useUTC: true,
    grid: { left: 42, right: 10, top: 12, bottom: 31 },
    tooltip: { trigger: 'axis', confine: true, renderMode: 'richText', backgroundColor: '#151b1d', borderColor: '#3b4745', textStyle: { color: '#e9eeee' } },
    xAxis: { type: 'time', minInterval: 60000, min: props.demo ? Date.parse(props.points[0]?.timestamp ?? '') : undefined,
      max: props.demo ? Date.parse(props.points.at(-1)?.timestamp ?? '') + 60000 : undefined,
      axisLine: { lineStyle: { color: '#5c6666' } }, axisTick: { show: false }, splitLine: { show: false },
      axisLabel: { color: '#c2c9ca', hideOverlap: true, formatter: (v: number) => props.demo && v === Date.UTC(2026, 0, 2) ? '24:00' : new Date(v).toISOString().slice(11, 16) } },
    yAxis: { type: 'value', min: 0, max: props.demo ? 800 : undefined, splitNumber: 4,
      axisLabel: { color: '#c2c9ca' }, splitLine: { lineStyle: { color: '#34403f', type: 'dashed' } } },
    series: [{ name: '流量', type: 'line', data: data.flow, symbol: 'none', connectNulls: false,
      lineStyle: { color: '#9ce9ce', width: 1.5 }, areaStyle: { color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
        colorStops: [{ offset: 0, color: '#94e8ca75' }, { offset: 1, color: '#94e8ca02' }] } } },
      { name: '报警', type: 'scatter', data: props.points.filter(p => p.alarm === true && p.flow_count !== null).map(p => [p.timestamp, p.flow_count]),
        symbolSize: 6, itemStyle: { color: '#ffba68', opacity: 1 }, z: 3 }],
  }, true)
}
watch(() => [props.points, props.demo], draw, { deep: true })
// Resize outside the observer delivery cycle; sizing must not reset zoom/options.
function resizeAfterPaint() {
  if (resizeFrame !== undefined) return
  resizeFrame = requestAnimationFrame(() => {
    resizeFrame = undefined
    if (!element.value?.clientWidth) return
    if (chart) chart.resize()
    else draw()
  })
}
onMounted(() => { draw(); if (typeof ResizeObserver !== 'undefined' && element.value) { observer = new ResizeObserver(resizeAfterPaint); observer.observe(element.value) } })
onBeforeUnmount(() => { observer?.disconnect(); if (resizeFrame !== undefined) cancelAnimationFrame(resizeFrame); chart?.dispose() })
</script>
<template><div ref="element" class="overview-chart" role="img" aria-label="流量趋势，薄荷色表示流量，橙色点表示报警；未知流量保留断点"></div></template>
