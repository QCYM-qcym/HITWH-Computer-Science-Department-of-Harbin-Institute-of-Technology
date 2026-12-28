<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts/core'
import { LineChart, ScatterChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { SVGRenderer } from 'echarts/renderers'
import { chartData } from './chart-data'
import { chartColors, minuteTooltip, minuteTooltipStyle, timeAxisLabel, tooltipTime } from './chart-tooltip'
import MinuteInspector from './MinuteInspector.vue'
import type { SeriesPoint } from '../types'
echarts.use([LineChart, ScatterChart, GridComponent, TooltipComponent, SVGRenderer])
const props = defineProps<{ points: SeriesPoint[]; demo: boolean; synthetic?: boolean; runId?: string }>()
const emit = defineEmits<{ select: [timestamp: string, runId: string] }>()
const element = ref<HTMLDivElement>()
const inspector = ref<InstanceType<typeof MinuteInspector>>()
const renderedCount = ref<number>()
const source = computed(() => props.demo ? 'demo' as const : props.synthetic ? 'synthetic' as const : 'task' as const)
let chart: echarts.ECharts | undefined, observer: ResizeObserver | undefined, resizeFrame: number | undefined
let rendered: ReturnType<typeof chartData> | undefined, manualPreview = false
function hideTip() { chart?.dispatchAction({ type: 'hideTip' }); chart?.dispatchAction({ type: 'updateAxisPointer', currTrigger: 'leave' }) }
function showTip(timestamp: number) {
  if (!chart || !rendered) return
  const index = rendered.flow.findIndex(value => Date.parse(value[0]) === timestamp && value[1] !== null)
  manualPreview = true
  try { if (index >= 0) chart.dispatchAction({ type: 'showTip', seriesIndex: 0, dataIndex: index }); else hideTip() }
  finally { manualPreview = false }
}
function draw() {
  if (!element.value?.clientWidth) return
  chart ??= echarts.init(element.value, undefined, { renderer: 'svg' })
  const data = chartData(props.points, !props.demo && props.points.length <= 1000 ? props.points.length : 480)
  rendered = data
  renderedCount.value = data.retainedCount
  chart.setOption({ animation: false, useUTC: true,
    grid: { left: 42, right: 10, top: 12, bottom: 31 },
    tooltip: { ...minuteTooltipStyle, formatter: minuteTooltip(props.points, props.demo ? 'demo' : props.synthetic ? 'synthetic' : 'task', props.runId) },
    xAxis: { type: 'time', minInterval: 60000, axisPointer: { snap: true }, min: props.demo ? Date.parse(props.points[0]?.timestamp ?? '') : undefined,
      max: props.demo ? Date.parse(props.points.at(-1)?.timestamp ?? '') + 60000 : undefined,
      axisLine: { lineStyle: { color: '#5c6666' } }, axisTick: { show: false }, splitLine: { show: false },
      axisLabel: { color: '#c2c9ca', hideOverlap: true, fontSize: 12, lineHeight: 14, formatter: timeAxisLabel(props.points, props.demo) } },
    yAxis: { type: 'value', min: 0, max: props.demo ? 800 : undefined, splitNumber: 4,
      axisLabel: { color: '#c2c9ca' }, splitLine: { lineStyle: { color: '#34403f', type: 'dashed' } } },
    series: [{ name: '流记录数', type: 'line', data: data.flow, symbol: 'none', connectNulls: false, itemStyle: { color: chartColors.flow },
      lineStyle: { color: chartColors.flow, width: 1.65 }, areaStyle: { color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
        colorStops: [{ offset: 0, color: '#94e8ca66' }, { offset: 0.7, color: '#7bceac22' }, { offset: 1, color: '#7bceac06' }] } } },
      { name: '报警', type: 'scatter', data: props.points.filter(p => p.alarm === true && p.flow_count !== null).map(p => [p.timestamp, p.flow_count]),
        symbolSize: 6, itemStyle: { color: '#ffba68', opacity: 1 }, z: 3 }],
  }, true)
  chart.off('updateAxisPointer')
  chart.on('updateAxisPointer', (params: unknown) => {
    if (manualPreview) return
    const axis = (params as { axesInfo?: { axisDim: string; value: unknown }[] }).axesInfo?.find(value => value.axisDim === 'x')
    if (axis) inspector.value?.preview(tooltipTime({ axisValue: axis.value }))
  })
}
watch(() => [props.points, props.demo, props.synthetic, props.runId], draw, { deep: true })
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
<template><MinuteInspector compact ref="inspector" :points="points" :source="source" :run-id="runId" :rendered-count="renderedCount" :show-tip="showTip" :hide-tip="hideTip" :allow-details="!demo && !!runId" @select="runId && emit('select', $event, runId)"><div ref="element" class="overview-chart" data-minute-chart tabindex="0" role="img" aria-label="流量趋势，薄荷色表示流记录数，橙色点表示报警；悬停或点按预览，左右键或 Home、End 逐分钟预览，未知值保留断点"></div></MinuteInspector></template>
