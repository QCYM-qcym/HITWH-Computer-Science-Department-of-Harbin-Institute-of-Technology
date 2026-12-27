<script setup lang="ts">
import { computed } from 'vue'
import { Check, Circle, LoaderCircle, TriangleAlert } from '@lucide/vue'
import type { RunStatus } from '../types'
const props = defineProps<{ status: RunStatus['status'] | 'accepted' | null }>()
const current = computed(() => ({ accepted: 0, queued: 1, running: 2, succeeded: 3, failed: 3 })[props.status ?? 'accepted'])
const stages = computed(() => [props.status === 'accepted' ? '已受理' : props.status ? '已提交' : '待提交', '排队', '运行', props.status === 'failed' ? '失败' : '完成'])
const done = (i: number) => !!props.status && (props.status === 'failed' ? i === 0 : i < current.value)
</script>
<template>
  <ol class="run-stages" aria-label="任务执行阶段">
    <li v-for="(label, i) in stages" :key="i" :class="{ done: done(i), current: i === current, failed: status === 'failed' && i === 3 }" :aria-current="i === current ? 'step' : undefined">
      <span class="stage-icon"><TriangleAlert v-if="status === 'failed' && i === 3" :size="15"/><Check v-else-if="done(i) || status === 'succeeded' && i === 3" :size="15"/><LoaderCircle v-else-if="status === 'running' && i === 2" :size="15"/><Circle v-else :size="13"/></span><span>{{ label }}</span>
    </li>
  </ol>
</template>
