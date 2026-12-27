<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import createGlobe, { type Globe } from 'cobe'

const props = defineProps<{ reduceMotion: boolean }>()
const host = ref<HTMLDivElement>(), globeCanvas = ref<HTMLCanvasElement>(), particles = ref<HTMLCanvasElement>()
const webgl = ref(false)
let globe: Globe | undefined, observer: ResizeObserver | undefined, intersection: IntersectionObserver | undefined
let raf = 0, resizeFrame = 0, last = 0, phase = 0, phi = 2.75, inView = true, alive = false
let context: CanvasRenderingContext2D | null = null, width = 0, height = 0, ratio = 1
let strand: CanvasGradient | undefined
const graphicsOptions: WebGLContextAttributes = { alpha: true, antialias: true, preserveDrawingBuffer: false }
const bands = [
  { rows: 9, amplitude: .15, period: .47, offset: 0, spread: 2.3, color: '#d2f8e9' },
  { rows: 7, amplitude: .105, period: .66, offset: 1.65, spread: 2.9, color: '#b5e5d6' },
  { rows: 5, amplitude: .12, period: .55, offset: -1.1, spread: 2.3, color: '#97cbbb' },
]
type Particle = { u: number; row: number; seed: number; scatter: boolean }
let clouds: Particle[][] = []
function seed(index: number) { const n = Math.sin(index * 127.1 + 311.7) * 43758.5453; return n - Math.floor(n) }
function prepareParticles() {
  const columns = Math.min(180, Math.ceil(width / 6))
  clouds = bands.map((band, b) => {
    const points: Particle[] = []
    for (let row = 0; row < band.rows; row++) {
      for (let col = 0; col < columns; col++) {
        const variation = seed(col * 17 + row * 97 + b * 311)
        points.push({ u: (col + variation * .6) / columns, row: row - (band.rows - 1) / 2, seed: variation, scatter: false })
        if (b === 0 && variation > .88) points.push({ u: (col + .5) / columns, row: (variation - .94) * 190, seed: seed(col + row * 37), scatter: true })
      }
    }
    return points
  })
}
function ribbonY(u: number, row: number, b: number) {
  const band = bands[b]!
  const travel = (u - .415) * Math.PI * 2 / band.period + band.offset - phase * .075
  const breath = 1 + Math.sin(u * 9 + b + phase * .12) ** 2 * .5
  return height * (.78 - b * .015) - Math.cos(travel + row * .019) * height * band.amplitude
    + Math.sin(u * 15 + b + phase * .1) * 3 + row * band.spread * breath
    + Math.sin(u * 21 + row * .7 + phase * .1) * (.65 + Math.abs(row) * .18)
}
function paint() {
  if (!alive || !context || !width) return
  context.clearRect(0, 0, width, height)
  for (let b = bands.length - 1; b >= 0; b--) {
    const band = bands[b]!
    // A translucent body keeps the ribbon continuous between the brighter particles.
    if (b === 0) {
      context.beginPath()
      for (let col = 0; col <= 170; col++) {
        const u = col / 170, y = ribbonY(u, -3.7, b)
        if (col === 0) context.moveTo(0, y); else context.lineTo(u * width, y)
      }
      for (let col = 170; col >= 0; col--) context.lineTo(col / 170 * width, ribbonY(col / 170, 3.7, b))
      context.closePath(); context.fillStyle = strand ?? band.color; context.globalAlpha = .12; context.fill()
    }
    // Slightly different folds keep the fine strands from forming a regular grid.
    if (b < 2) {
      context.strokeStyle = strand ?? '#b9f1df'; context.lineWidth = b === 0 ? .6 : .4
      for (const row of b === 0 ? [-3.3, -2.1, -.8, .5, 1.9, 3.2] : [-1, 1]) {
        context.beginPath()
        for (let col = 0; col <= 170; col++) {
          const u = col / 170, y = ribbonY(u, row, b)
          if (col === 0) context.moveTo(0, y); else context.lineTo(u * width, y)
        }
        context.globalAlpha = b === 0 ? row === -.8 ? .65 : .34 : .16; context.stroke()
      }
    }
    context.fillStyle = band.color
    for (const point of clouds[b] ?? []) {
      const u = (point.u + phase * .05 / (1 + b * .2)) % 1
      const highlight = ((1 + Math.cos(u * 13.1 - 5.5 - phase * 1.1 + b * 1.7 + point.row * .025)) / 2) ** 7
      const fade = Math.min(1, u * 9, (1 - u) * 22)
      const density = point.scatter ? .7 + point.seed * .3 : (1 - Math.min(.65, Math.abs(point.row) / 13)) * (.57 + point.seed * .43)
      context.globalAlpha = fade * density * (point.scatter ? .14 + highlight * .35 : (b === 0 ? .42 : .12) + highlight * (b === 0 ? .55 : .35))
      const y = ribbonY(u, point.row, b) + (point.scatter ? Math.sin(point.seed * 40 + phase * .18) * 11 : Math.sin(point.seed * 23) * .7)
      const radius = point.scatter ? .45 + point.seed * .35 : (b === 0 ? .58 : .43) + highlight * .57
      context.beginPath(); context.arc(u * width, y, radius, 0, Math.PI * 2); context.fill()
    }
  }
  context.globalAlpha = 1
}
function resize() {
  if (!alive || !host.value || !particles.value || !globeCanvas.value) return
  const nextWidth = host.value.clientWidth, nextHeight = host.value.clientHeight
  if (nextWidth !== width || nextHeight !== height) {
    width = nextWidth; height = nextHeight
    particles.value.width = Math.round(width * ratio); particles.value.height = Math.round(height * ratio)
    if (context) {
      context.setTransform(ratio, 0, 0, ratio, 0, 0)
      strand = context.createLinearGradient(0, 0, width, 0)
      strand.addColorStop(0, '#c9ffe900'); strand.addColorStop(.34, '#c9ffe9a0')
      strand.addColorStop(.62, '#b9f0dd90'); strand.addColorStop(.94, '#c4ffe8b0'); strand.addColorStop(1, '#c4ffe866')
    }
    prepareParticles()
  }
  const size = globeCanvas.value.clientWidth
  // COBE applies initialization DPR internally; these remain logical dimensions.
  globe?.update({ width: size, height: size })
  paint()
}
function queueResize() {
  if (!alive || resizeFrame) return
  resizeFrame = requestAnimationFrame(() => { resizeFrame = 0; resize(); if (!raf && canAnimate()) start() })
}
function canAnimate() { return alive && Boolean(globe || context) && width > 0 && !props.reduceMotion && !document.hidden && inView }
function frame(time: number) {
  if (!canAnimate()) { raf = 0; return }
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
  if (!alive) return
  paint()
  if (canAnimate()) raf = requestAnimationFrame(frame)
}
const contextLost = (event: Event) => { event.preventDefault(); if (!alive) return; webgl.value = false; globe?.destroy(); globe = undefined; start() }
watch(() => props.reduceMotion, start)
onMounted(() => {
  if (navigator.userAgent.includes('jsdom')) return
  alive = true; ratio = Math.min(window.devicePixelRatio || 1, 1.5)
  try { context = particles.value?.getContext('2d') ?? null } catch { /* CSS fallback is always available. */ }
  if (globeCanvas.value) {
    try {
      const graphics = globeCanvas.value.getContext('webgl2', graphicsOptions) ?? globeCanvas.value.getContext('webgl', graphicsOptions)
      if (graphics) {
        const size = globeCanvas.value.clientWidth || 640
        globe = createGlobe(globeCanvas.value, { width: size, height: size, devicePixelRatio: ratio,
          phi, theta: .3, dark: 1, diffuse: 1.3, mapSamples: 32000, mapBrightness: 2.8,
          mapBaseBrightness: 0, baseColor: [.7, .76, .74], markerColor: [.6, .96, .83],
          glowColor: [.06, .11, .09], opacity: .96, scale: 1, markers: [], context: graphicsOptions })
        webgl.value = true
        globeCanvas.value.addEventListener('webglcontextlost', contextLost)
      }
    } catch { webgl.value = false }
  }
  resize(); start(); document.addEventListener('visibilitychange', start)
  if (typeof ResizeObserver !== 'undefined' && host.value) { observer = new ResizeObserver(queueResize); observer.observe(host.value) }
  if (typeof IntersectionObserver !== 'undefined' && host.value) {
    intersection = new IntersectionObserver(entries => { if (!alive) return; inView = entries[0]?.isIntersecting ?? true; start() })
    intersection.observe(host.value)
  }
})
onBeforeUnmount(() => {
  alive = false; cancelAnimationFrame(raf); cancelAnimationFrame(resizeFrame)
  observer?.disconnect(); intersection?.disconnect(); document.removeEventListener('visibilitychange', start)
  globeCanvas.value?.removeEventListener('webglcontextlost', contextLost); globe?.destroy(); globe = undefined; context = null; clouds = []; strand = undefined
})
</script>
<template>
  <div ref="host" class="globe-scene" aria-hidden="true" :data-motion="reduceMotion ? 'still' : 'animated'">
    <div class="globe-halo"></div><div v-if="!webgl" class="globe-fallback"><i v-for="n in 9" :key="n" :style="{ transform: `rotate(${n * 20}deg)` }"></i></div>
    <canvas ref="globeCanvas" :class="['globe-canvas', { 'is-unavailable': !webgl }]"></canvas>
    <svg class="globe-light" viewBox="0 0 640 640"><defs><linearGradient id="rim-light"><stop stop-color="#e5fff3" stop-opacity="0"/><stop offset=".42" stop-color="#e5fff3" stop-opacity=".97"/><stop offset=".86" stop-color="#bff8dd" stop-opacity=".3"/><stop offset="1" stop-color="#bff8dd" stop-opacity="0"/></linearGradient><radialGradient id="planet-shade" cx="69%" cy="13%" r="95%"><stop offset=".25" stop-color="#03090b" stop-opacity="0"/><stop offset=".55" stop-color="#03090b" stop-opacity=".06"/><stop offset=".8" stop-color="#03090b" stop-opacity=".44"/><stop offset="1" stop-color="#03090b" stop-opacity=".9"/></radialGradient></defs><circle cx="320" cy="320" r="256" fill="url(#planet-shade)"/><path class="atmosphere-trace" d="M71 275 A258 258 0 0 1 548 190"/><path class="atmosphere-rim" d="M318 64 A256 256 0 0 1 543 194" fill="none" stroke="url(#rim-light)" stroke-width="1.8"/></svg>
    <canvas ref="particles" class="particle-canvas"></canvas>
  </div>
</template>
