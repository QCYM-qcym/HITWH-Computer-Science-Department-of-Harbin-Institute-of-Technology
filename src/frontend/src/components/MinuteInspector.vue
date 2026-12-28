<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { SeriesPoint } from '../types'
import { chartDateRange, minuteReading, type ChartSource } from './chart-tooltip'
import '../chart-inspection.css'
const props = defineProps<{ points: SeriesPoint[]; source: ChartSource; showTip: (timestamp: number) => void; hideTip: () => void; allowDetails?: boolean; runId?: string; renderedCount?: number; compact?: boolean }>()
const emit = defineEmits<{ select: [timestamp: string] }>()
const timestamp = ref<number>(), opened = ref(false), announcement = ref('')
const indices = computed(() => new Map(props.points.map((point, index) => [Date.parse(point.timestamp), index])))
const index = computed(() => timestamp.value === undefined ? -1 : indices.value.get(timestamp.value) ?? -1)
const point = computed(() => index.value < 0 ? undefined : props.points[index.value])
const reading = computed(() => minuteReading(point.value, timestamp.value, props.source))
const dates = computed(() => chartDateRange(props.points))
const unplottedAlarms = computed(() => props.points.map((point, index) => ({ point, index })).filter(({ point }) => point.valid && point.alarm === true && point.flow_count === null))
function preview(value: number | undefined) { timestamp.value = value }
function inspect(at: number) {
  const next = props.points[at]
  if (!next) return
  timestamp.value = Date.parse(next.timestamp); opened.value = true
  const value = reading.value
  announcement.value = `${value.time}，${value.source}。流记录数${value.flow}，${props.source === 'demo' ? '' : `异常分数${value.score}，阈值${value.threshold}，`}报警判断${value.alarm}。${value.reason}`
  props.showTip(timestamp.value)
}
function step(delta: number) { inspect(index.value < 0 ? delta < 0 ? props.points.length - 1 : 0 : Math.max(0, Math.min(props.points.length - 1, index.value + delta))) }
function toggle(event: Event) {
  opened.value = (event.target as HTMLDetailsElement).open
  if (opened.value && timestamp.value === undefined) inspect(0)
}
function keydown(event: KeyboardEvent) {
  if (event.ctrlKey || event.metaKey || event.altKey) return
  if (!(event.target instanceof HTMLElement) || !event.target.hasAttribute('data-minute-chart')) return
  if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') { event.preventDefault(); step(event.key === 'ArrowRight' ? 1 : -1) }
  else if (event.key === 'Home' || event.key === 'End') { event.preventDefault(); inspect(event.key === 'Home' ? 0 : props.points.length - 1) }
  else if (event.key === 'Escape') { opened.value = false; announcement.value = ''; props.hideTip() }
  else if (event.key === 'Enter' && props.allowDetails && point.value) { event.preventDefault(); emit('select', point.value.timestamp) }
}
watch(() => props.points, () => { timestamp.value = undefined; opened.value = false; announcement.value = '' })
defineExpose({ preview })
</script>
<template>
  <div :class="['minute-inspector', { 'compact-inspector': compact }]" @keydown="keydown"><slot/>
    <div v-if="!compact" class="chart-context"><span>{{ dates }}</span><code v-if="runId" :title="runId">{{ runId }}</code><span v-if="renderedCount !== undefined && renderedCount < points.length" class="chart-sampling">曲线 {{ renderedCount }}/{{ points.length }} 点 · 抽样保留极值</span></div>
    <button v-if="unplottedAlarms.length" type="button" class="minute-unplotted" title="流记录数未知，不按0绘制；预览当前页原始分钟" @click="inspect(unplottedAlarms[0]!.index)">{{ unplottedAlarms.length }} 个报警分钟 · 流记录数未知 ↗</button>
    <details class="minute-peek" :open="opened" @toggle="toggle"><summary><span class="peek-toggle">逐分钟预览</span><span v-if="compact" class="chart-context"><span>{{ dates }}</span><code v-if="runId" :title="runId">{{ runId }}</code><span v-if="renderedCount !== undefined && renderedCount < points.length" class="chart-sampling">曲线 {{ renderedCount }}/{{ points.length }} 点 · 抽样保留极值</span></span><span class="peek-shortcut"><kbd>←</kbd><kbd>→</kbd><span v-if="!compact || opened">仅查看，不改变详情</span></span></summary>
      <section v-if="opened" aria-label="逐分钟预览读数" class="peek-readout"><div class="peek-heading"><time>{{ reading.time }}</time><span>{{ reading.source }}</span></div>
        <dl :class="{ 'demo-readout': source === 'demo' }"><div><dt><i class="peek-dot flow"></i>流记录数</dt><dd>{{ reading.flow }}</dd></div><template v-if="source !== 'demo'"><div><dt><i class="peek-dot score"></i>异常分数</dt><dd>{{ reading.score }}</dd></div><div><dt><i class="peek-dot threshold"></i>阈值</dt><dd>{{ reading.threshold }}</dd></div></template><div><dt><i class="peek-dot alarm"></i>报警判断</dt><dd :class="{ 'peek-alarm': reading.alarmed }">{{ reading.alarm }}</dd></div></dl>
        <p v-if="reading.reason" class="peek-reason">{{ reading.reason }}</p><div class="peek-controls"><div><button type="button" class="text-button" :disabled="!points.length || index === 0" @click="step(-1)">← 上一分钟预览</button><button type="button" class="text-button" :disabled="!points.length || index === points.length - 1" @click="step(1)">下一分钟预览 →</button></div><button v-if="allowDetails" type="button" class="text-button" :disabled="!point" @click="point && emit('select', point.timestamp)">打开此分钟详情 ↗</button></div>
      </section></details><output class="sr-only" aria-live="polite" aria-atomic="true">{{ announcement }}</output>
  </div>
</template>
