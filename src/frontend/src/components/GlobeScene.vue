<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import createGlobe, { type Globe } from 'cobe'

const props = defineProps<{ reduceMotion: boolean }>()
const host = ref<HTMLDivElement>(), globeCanvas = ref<HTMLCanvasElement>(), particles = ref<HTMLCanvasElement>()
const webgl = ref(false)
let globe: Globe | undefined, observer: ResizeObserver | undefined, intersection: IntersectionObserver | undefined
let raf = 0, last = 0, phase = 0, phi = 2.75, inView = true
let context: CanvasRenderingContext2D | null = null, width = 0, height = 0, ratio = 1
let strand: CanvasGradient | undefined
const graphicsOptions: WebGLContextAttributes = { alpha: true, antialias: true, preserveDrawingBuffer: false }
function paint() {
  if (!context || !width) return
  context.clearRect(0, 0, width, height)
  const columns = Math.min(175, Math.ceil(width / 6))
  for (let ribbon = 0; ribbon < 3; ribbon++) {
    for (let row = 0; row < 8; row++) {
      context.beginPath()
      for (let col = 0; col <= columns; col++) {
        const u = col / columns
        const travel = (u - .415) * Math.PI * 2 / (.46 + ribbon * .055) + ribbon * 1.1 - phase * .24
        const spread = (row - 3.5) * (1.7 + Math.sin(u * 9 + ribbon + phase * .1) ** 2 * 2)
        const y = height * .79 - Math.cos(travel + row * .025) * (height * .125 - ribbon * 4) + Math.sin(u * 15 + ribbon + phase * .12) * 4 + spread - ribbon * 5
        if (col === 0) context.moveTo(0, y); else context.lineTo(u * width, y)
      }
      context.globalAlpha = ribbon === 0 ? .3 : .16
      context.strokeStyle = strand ?? '#b9f1df'; context.lineWidth = .55; context.stroke()
      context.globalAlpha = 1
      for (let col = 0; col <= columns; col++) {
        const u = (col + Math.sin(col * 2.63 + row * 1.7) * .15) / columns
        const travel = (u - .415) * Math.PI * 2 / (.46 + ribbon * .055) + ribbon * 1.1 - phase * .24
        const spread = (row - 3.5) * (1.7 + Math.sin(u * 9 + ribbon + phase * .1) ** 2 * 2)
        const y = height * .79 - Math.cos(travel + row * .025) * (height * .125 - ribbon * 4) + Math.sin(u * 15 + ribbon + phase * .12) * 4 + spread - ribbon * 5
        const highlight = ((1 + Math.sin(u * 18 - phase + ribbon + row * .04)) / 2) ** 7
        const fade = Math.min(1, u * 8) * (1 - Math.abs(row - 3.5) / 8)
        const alpha = (.1 + highlight * (ribbon === 0 ? .84 : .54)) * fade
        context.fillStyle = `rgba(194,246,230,${alpha})`
        context.beginPath(); context.arc(u * width, y, .45 + highlight * .55, 0, Math.PI * 2); context.fill()
      }
    }
  }
}
function resize() {
  if (!host.value || !particles.value || !globeCanvas.value) return
  width = host.value.clientWidth; height = host.value.clientHeight
  particles.value.width = width * ratio; particles.value.height = height * ratio
  if (context) {
    context.setTransform(ratio, 0, 0, ratio, 0, 0)
    strand = context.createLinearGradient(0, 0, width, 0)
    strand.addColorStop(0, '#b7f8e000'); strand.addColorStop(.27, '#b7f8e080')
    strand.addColorStop(.6, '#b7f8e044'); strand.addColorStop(1, '#b7f8e099')
  }
  const size = globeCanvas.value.clientWidth
  // COBE applies its initialization DPR internally: pass logical, not multiplied sizes.
  globe?.update({ width: size, height: size })
  paint()
}
function frame(time: number) {
  const delta = last ? time - last : 1000 / 30
  if (delta >= 1000 / 30) {
    const elapsed = Math.min(delta, 100)
    phi += elapsed * .000009; phase += elapsed * .00028
    globe?.update({ phi }); paint(); last = time
  }
  raf = requestAnimationFrame(frame)
}
function start() {
  cancelAnimationFrame(raf); raf = 0; last = 0
  paint()
  if (!props.reduceMotion && !document.hidden && inView) raf = requestAnimationFrame(frame)
}
const contextLost = (event: Event) => { event.preventDefault(); webgl.value = false; globe?.destroy(); globe = undefined }
watch(() => props.reduceMotion, start)
onMounted(() => {
  if (navigator.userAgent.includes('jsdom')) return
  ratio = Math.min(window.devicePixelRatio || 1, 1.5)
  try { context = particles.value?.getContext('2d') ?? null } catch { /* A static CSS globe remains available. */ }
  if (globeCanvas.value) {
    try {
      const graphics = globeCanvas.value.getContext('webgl2', graphicsOptions) ?? globeCanvas.value.getContext('webgl', graphicsOptions)
      if (graphics) {
        const size = globeCanvas.value.clientWidth || 560
        globe = createGlobe(globeCanvas.value, { width: size, height: size, devicePixelRatio: ratio,
          phi, theta: .3, dark: 1, diffuse: 1.3, mapSamples: 32000, mapBrightness: 5.3,
          mapBaseBrightness: 0, baseColor: [.4, .48, .47], markerColor: [.6, .96, .83],
          glowColor: [.16, .27, .23], opacity: .94, scale: .94, markers: [], context: graphicsOptions })
        webgl.value = true
        globeCanvas.value.addEventListener('webglcontextlost', contextLost)
      }
    } catch { webgl.value = false }
  }
  resize(); start(); document.addEventListener('visibilitychange', start)
  if (typeof ResizeObserver !== 'undefined' && host.value) { observer = new ResizeObserver(resize); observer.observe(host.value) }
  if (typeof IntersectionObserver !== 'undefined' && host.value) {
    intersection = new IntersectionObserver(entries => { inView = entries[0]?.isIntersecting ?? true; start() })
    intersection.observe(host.value)
  }
})
onBeforeUnmount(() => { cancelAnimationFrame(raf); observer?.disconnect(); intersection?.disconnect(); document.removeEventListener('visibilitychange', start); globeCanvas.value?.removeEventListener('webglcontextlost', contextLost); globe?.destroy() })
</script>
<template>
  <div ref="host" class="globe-scene" aria-hidden="true" :data-motion="reduceMotion ? 'still' : 'animated'">
    <div class="globe-halo"></div><div v-if="!webgl" class="globe-fallback"><i v-for="n in 9" :key="n" :style="{ transform: `rotate(${n * 20}deg)` }"></i></div>
    <canvas ref="globeCanvas" class="globe-canvas"></canvas>
    <svg class="globe-light" viewBox="0 0 640 640"><defs><linearGradient id="rim-light"><stop stop-color="#d9ffee" stop-opacity="0"/><stop offset=".45" stop-color="#d9ffee" stop-opacity=".95"/><stop offset="1" stop-color="#b1f8d9" stop-opacity="0"/></linearGradient><radialGradient id="planet-shade" cx="74%" cy="22%" r="87%"><stop offset=".3" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#03090a" stop-opacity=".6"/></radialGradient></defs><circle cx="320" cy="320" r="241" fill="url(#planet-shade)"/><path class="orbit-back" d="M68 370C-3 250 470 96 577 233"/><path class="orbit-front" d="M577 233C674 350 188 544 68 370"/><path class="atmosphere-rim" d="M320 79 A241 241 0 0 1 530 202" fill="none" stroke="url(#rim-light)" stroke-width="1.7"/></svg>
    <canvas ref="particles" class="particle-canvas"></canvas>
  </div>
</template>
