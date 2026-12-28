<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts/core'
import { LineChart, ScatterChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent, DataZoomComponent } from 'echarts/components'
import { SVGRenderer } from 'echarts/renderers'
import type { SeriesPoint } from '../types'
import { chartData } from './chart-data'
import { minuteTooltip, minuteTooltipStyle, timeAxisLabel, tooltipTime } from './chart-tooltip'
import MinuteInspector from './MinuteInspector.vue'
echarts.use([LineChart, ScatterChart, GridComponent, TooltipComponent, LegendComponent, DataZoomComponent, SVGRenderer])
const props = defineProps<{ points: SeriesPoint[]; budget: number; synthetic?: boolean; runId?: string }>()
const emit = defineEmits<{ select: [timestamp: string] }>()
const element = ref<HTMLDivElement>()
const inspector = ref<InstanceType<typeof MinuteInspector>>()
const renderedCount = ref<number>()
const source = computed(() => props.synthetic ? 'synthetic' as const : 'task' as const)
let chart: echarts.ECharts | undefined, observer: ResizeObserver | undefined, resizeFrame: number | undefined
let rendered: ReturnType<typeof chartData> | undefined, manualPreview = false
let previousPoints: SeriesPoint[] | undefined, previousRunId: string | undefined
function hideTip() { chart?.dispatchAction({ type: 'hideTip' }); chart?.dispatchAction({ type: 'updateAxisPointer', currTrigger: 'leave' }) }
function showTip(timestamp: number) {
  if (!chart || !rendered) return
  const flow = rendered.flow.findIndex(value => Date.parse(value[0]) === timestamp && value[1] !== null)
  const score = rendered.score.findIndex(value => Date.parse(value[0]) === timestamp && value[1] !== null)
  manualPreview = true
  try { if (flow >= 0 || score >= 0) chart.dispatchAction({ type: 'showTip', seriesIndex: flow >= 0 ? 0 : 1, dataIndex: flow >= 0 ? flow : score }); else hideTip() }
  finally { manualPreview = false }
}
function draw() {
  if (!element.value || !element.value.clientWidth) return
  const previous = chart && previousPoints === props.points && previousRunId === props.runId ? chart.getOption() as { dataZoom?: { start?: number; end?: number }[]; legend?: { selected?: Record<string, boolean> }[] } : undefined
  const savedWindow = previous?.dataZoom?.[0]
  const zoom = savedWindow ? { start: savedWindow.start, end: savedWindow.end } : {}
  chart ??= echarts.init(element.value, undefined, { renderer: 'svg' })
  const data = chartData(props.points, props.budget)
  rendered = data
  renderedCount.value = data.retainedCount
  const axis = { type: 'time', minInterval: 60000, axisPointer: { snap: true }, axisLine: { show: false }, axisTick: { show: false }, splitLine: { show: false }, axisLabel: { color: '#a5bbb0', fontSize: 11, lineHeight: 13, formatter: timeAxisLabel(props.points) } }
  chart.setOption({
    animation: false, useUTC: true, color: ['#9ce9ce', '#9eb8ed', '#a5b4aa', '#ffba68'],
    axisPointer: { link: [{ xAxisIndex: [0, 1] }] },
    tooltip: { ...minuteTooltipStyle, formatter: minuteTooltip(props.points, props.synthetic ? 'synthetic' : 'task', props.runId) },
    legend: { top: 0, right: 0, icon: 'roundRect', itemWidth: 13, itemHeight: 4, textStyle: { color: '#aec2b6', fontSize: 11 }, selected: previous?.legend?.[0]?.selected },
    grid: [{ left: 50, right: 24, top: 45, height: '29%' }, { left: 50, right: 24, top: '57%', height: '29%' }],
    xAxis: [{ ...axis, gridIndex: 0 }, { ...axis, gridIndex: 1 }],
    yAxis: [{ type: 'value', name: '流记录数', axisLabel: { color: '#94aa9c' }, nameTextStyle: { color: '#94aa9c' }, splitLine: { lineStyle: { color: '#304438' } } }, { type: 'value', name: '异常分数', gridIndex: 1, axisLabel: { color: '#94aa9c' }, nameTextStyle: { color: '#94aa9c' }, splitLine: { lineStyle: { color: '#304438' } } }],
    dataZoom: [{ type: 'inside', xAxisIndex: [0, 1], ...zoom }, { type: 'slider', xAxisIndex: [0, 1], bottom: 0, height: 15, borderColor: '#3c5346', backgroundColor: '#102018', fillerColor: '#68b78d25', textStyle: { color: '#9bbda6' }, ...zoom }],
    series: [
      { name: '流记录数', type: 'line', data: data.flow, connectNulls: false, symbolSize: 6, lineStyle: { width: 2 }, areaStyle: { opacity: 0.06 } },
      { name: '异常分数', type: 'line', data: data.score, xAxisIndex: 1, yAxisIndex: 1, connectNulls: false, symbolSize: 6, lineStyle: { width: 2 } },
      { name: '阈值', type: 'line', data: data.threshold, xAxisIndex: 1, yAxisIndex: 1, connectNulls: false, symbol: 'none', lineStyle: { type: 'dashed', width: 1.4 } },
      { name: '报警', type: 'scatter', data: data.alarms, xAxisIndex: 1, yAxisIndex: 1, symbolSize: 10, z: 10, itemStyle: { color: '#ffba68', borderColor: '#152018', borderWidth: 2 } },
    ],
  }, true)
  previousPoints = props.points; previousRunId = props.runId
  chart.off('click')
  chart.on('click', params => { inspector.value?.preview(tooltipTime(params)) })
  chart.off('updateAxisPointer')
  chart.on('updateAxisPointer', (params: unknown) => {
    if (manualPreview) return
    const axis = (params as { axesInfo?: { axisDim: string; value: unknown }[] }).axesInfo?.find(value => value.axisDim === 'x')
    if (axis) inspector.value?.preview(tooltipTime({ axisValue: axis.value }))
  })
}
watch(() => [props.points, props.budget, props.synthetic, props.runId], draw, { deep: true })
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
<template><MinuteInspector ref="inspector" :points="points" :source="source" :run-id="runId" :rendered-count="renderedCount" :show-tip="showTip" :hide-tip="hideTip" allow-details @select="emit('select', $event)"><div ref="element" class="replay-chart" data-minute-chart tabindex="0" role="img" aria-label="按 UTC 对齐的流量与异常分数曲线；悬停或点按仅预览，左右键或 Home、End 逐分钟预览，回车打开该分钟详情；缺失值保留断点"></div></MinuteInspector></template>
