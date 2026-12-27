<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import createGlobe, { type Globe } from 'cobe'

const props = defineProps<{ reduceMotion: boolean }>()
const host = ref<HTMLDivElement>(), globeCanvas = ref<HTMLCanvasElement>(), particles = ref<HTMLCanvasElement>()
const webgl = ref(false)
let globe: Globe | undefined, observer: ResizeObserver | undefined, raf = 0, last = 0, phase = 0, phi = 2.75
let context: CanvasRenderingContext2D | null = null, width = 0, height = 0, ratio = 1
const contextLost = (event: Event) => { event.preventDefault(); webgl.value = false }
function paint() {
  if (!context || !width) return
  context.clearRect(0, 0, width, height)
  for (let ribbon = 0; ribbon < 3; ribbon++) {
    for (let row = 0; row < 12; row++) {
      for (let col = 0; col < 235; col++) {
        const x = col / 234 * width + Math.sin(col * 5.19 + row * 2.7) * .9
        const u = x / width
        const envelope = Math.min(1, u * 8)
        const travel = u * Math.PI * 2 / (.46 + ribbon * .055) - 5.67 + ribbon * 1.38 - phase * .3
        const wave = -Math.cos(travel + row * .027) * (43 - ribbon * 5) + Math.sin(u * 18 + phase + ribbon) * 7
        const spread = (row - 5.5) * (2.1 + 1.6 * Math.sin(u * 8 + ribbon + phase * .4) ** 2)
        const y = height * .79 + wave + spread - ribbon * 7 + Math.sin(col * 2.3 + row * 4.7) * .85
        const shine = Math.sin(u * 15 - phase * .8 + row * .17 + ribbon) ** 8
        const a = ((ribbon === 0 ? .16 : .06) + shine * (ribbon === 0 ? .88 : .61)) * envelope * (1 - Math.abs(row - 5.5) / 11)
        context.fillStyle = `rgba(190,247,229,${a})`
        context.beginPath(); context.arc(x, y, shine > .6 ? .95 : .55, 0, Math.PI * 2); context.fill()
      }
    }
  }
}
function resize() {
  if (!host.value || !particles.value || !globeCanvas.value) return
  width = host.value.clientWidth; height = host.value.clientHeight
  ratio = Math.min(window.devicePixelRatio || 1, 1.5)
  particles.value.width = width * ratio; particles.value.height = height * ratio
  context?.setTransform(ratio, 0, 0, ratio, 0, 0)
  const size = globeCanvas.value.clientWidth
  globe?.update({ width: size * ratio, height: size * ratio, devicePixelRatio: ratio })
  paint()
}
function frame(time: number) {
  if (!document.hidden && !props.reduceMotion) {
    const delta = last ? Math.min(time - last, 50) : 0
    phi += delta * .000009; phase += delta * .00045
    globe?.update({ phi }); paint()
  }
  last = time
  raf = requestAnimationFrame(frame)
}
function start() {
  cancelAnimationFrame(raf); last = 0; paint()
  if (!props.reduceMotion) raf = requestAnimationFrame(frame)
}
watch(() => props.reduceMotion, start)
onMounted(() => {
  // jsdom has no graphics implementation; real browsers still exercise the fallback.
  if (navigator.userAgent.includes('jsdom')) return
  try { context = particles.value?.getContext('2d') ?? null } catch { /* CSS fallback stays visible. */ }
  if (globeCanvas.value) {
    try {
      const size = globeCanvas.value.clientWidth || 560
      globe = createGlobe(globeCanvas.value, { width: size * 1.5, height: size * 1.5, devicePixelRatio: 1.5,
        phi, theta: .3, dark: 1, diffuse: 1.15, mapSamples: 36000, mapBrightness: 5.3,
        mapBaseBrightness: 0, baseColor: [.4, .48, .47], markerColor: [.6, .96, .83],
        glowColor: [.24, .38, .33], opacity: .9, scale: .94, markers: [],
        context: { alpha: true, antialias: true, preserveDrawingBuffer: true } })
      webgl.value = true
      globeCanvas.value.addEventListener('webglcontextlost', contextLost)
    } catch { webgl.value = false }
  }
  resize(); start()
  if (typeof ResizeObserver !== 'undefined' && host.value) {
    observer = new ResizeObserver(resize); observer.observe(host.value)
  }
})
onBeforeUnmount(() => { cancelAnimationFrame(raf); observer?.disconnect(); globeCanvas.value?.removeEventListener('webglcontextlost', contextLost); globe?.destroy() })
</script>
<template>
  <div ref="host" class="globe-scene" aria-hidden="true" :data-motion="reduceMotion ? 'still' : 'animated'">
    <div class="globe-halo"></div><div v-if="!webgl" class="globe-fallback"><i v-for="n in 9" :key="n" :style="{ transform: `rotate(${n * 20}deg)` }"></i></div>
    <canvas ref="globeCanvas" class="globe-canvas"></canvas>
    <svg class="globe-light" viewBox="0 0 640 640"><defs><linearGradient id="rim-light"><stop stop-color="#d9ffee" stop-opacity="0"/><stop offset=".45" stop-color="#d9ffee" stop-opacity=".9"/><stop offset="1" stop-color="#b1f8d9" stop-opacity="0"/></linearGradient></defs><path d="M320 79 A241 241 0 0 1 530 202" fill="none" stroke="url(#rim-light)" stroke-width="1.7"/></svg>
    <canvas ref="particles" class="particle-canvas"></canvas>
  </div>
</template>
