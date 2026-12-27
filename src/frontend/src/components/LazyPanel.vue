<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, shallowRef, watch, type Component } from 'vue'
import { LoaderCircle, RotateCw, TriangleAlert } from '@lucide/vue'

defineOptions({ inheritAttrs: false })
const props = withDefaults(defineProps<{ loader: () => Promise<{ default: Component }>; label: string; kind?: 'page' | 'chart' }>(), { kind: 'page' })
const resolved = shallowRef<Component>()
const phase = ref<'loading' | 'ready' | 'error'>('loading')
let generation = 0, alive = true, timer: ReturnType<typeof setTimeout> | undefined

async function load() {
  clearTimeout(timer)
  const request = ++generation
  resolved.value = undefined; phase.value = 'loading'
  const pendingTimer = setTimeout(() => {
    if (alive && request === generation) { generation++; phase.value = 'error' }
  }, 15000)
  timer = pendingTimer
  try {
    const module = await props.loader()
    if (alive && request === generation) { resolved.value = module.default; phase.value = 'ready' }
  } catch {
    if (alive && request === generation) phase.value = 'error'
  } finally {
    clearTimeout(pendingTimer)
    if (timer === pendingTimer) timer = undefined
  }
}
watch(() => props.loader, () => { if (alive) void load() })
onMounted(() => { void load() })
onBeforeUnmount(() => { alive = false; generation++; clearTimeout(timer) })
</script>
<template>
  <component v-if="resolved" :is="resolved" v-bind="$attrs"/>
  <section v-else :class="['lazy-panel', { 'is-chart': kind === 'chart' }]" :data-async-state="phase" :role="phase === 'error' ? 'alert' : 'status'" :aria-busy="phase === 'loading'">
    <template v-if="phase === 'loading'"><LoaderCircle class="lazy-spinner" :size="20" aria-hidden="true"/><p>正在载入{{ label }}…</p></template>
    <template v-else><TriangleAlert :size="22" aria-hidden="true"/><p>{{ label }}未能载入</p><span>检查网络后重试，当前会话会保留。</span><button type="button" class="secondary" @click="load"><RotateCw :size="15"/>重新载入</button></template>
  </section>
</template>
