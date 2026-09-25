<script setup lang="ts">
import {computed, ref, useId} from 'vue'
import {useElementSize} from '@composables/useElementSize'
import {linearScale, niceTicks, niceTimeTicks, dedupeByPixelGap, dedupeByLabel, addTimeUnit} from '@utils/charts/scales'
import type {TimeUnit} from '@utils/charts/scales'
import type {ChartSeries, Margin, PixelSeries, ScaleType, XValue, ActiveItem} from '@utils/charts/types'
import LucideDynamicIcon from "@components/icons/LucideDynamicIcon.vue";

const props = withDefaults(
    defineProps<{
      series: ChartSeries[]
      height?: number
      margin?: Partial<Margin>
      xScaleType?: ScaleType
      includeZero?: boolean
      yDomain?: [number, number]
      xTicksCount?: number
      yTicksCount?: number
      showGrid?: boolean
      showXAxis?: boolean
      showYAxis?: boolean
      showLegend?: boolean
      showTooltip?: boolean
      colors?: string[]
      xTimeUnit?: TimeUnit
      xFormat?: (value: XValue) => string
      yFormat?: (value: number) => string
      extendXDomain?: 'none' | 'time-unit'
      emptyLabel?: string
      /** Enables wheel zoom, drag-to-select zoom, and pinch-zoom on the x-axis. */
      zoomable?: boolean
      /** Minimum visible span, as a fraction of the full x domain. Prevents zooming into a single point. */
      minZoomSpanRatio?: number
    }>(),
    {
      height: 320,
      margin: () => ({top: 16, right: 16, bottom: 32, left: 48}),
      xScaleType: 'linear',
      includeZero: true,
      yDomain: undefined,
      xTicksCount: undefined,
      yTicksCount: 5,
      showGrid: true,
      showXAxis: true,
      showYAxis: true,
      showLegend: true,
      showTooltip: true,
      colors: () => ['#2563eb', '#10b981', '#f97316', '#8b5cf6', '#ec4899', '#06b6d4', '#f59e0b', '#ef4444'],
      xFormat: undefined,
      yFormat: undefined,
      extendXDomain: 'none',
      emptyLabel: 'Aucune donnée pour cette période.',
      zoomable: false,
      minZoomSpanRatio: 0.02,
    },
)

const emit = defineEmits<{
  (e: 'pointHover', payload: { index: number; x: XValue }): void
  (e: 'pointLeave'): void
  (e: 'update:hiddenSeries', ids: string[]): void
  (e: 'zoomChange', domain: [number, number] | null): void
}>()

const clipId = `chart-clip-${useId()}`
const containerRef = ref<HTMLElement | null>(null)
const plotRef = ref<SVGRectElement | null>(null)
const {width} = useElementSize(containerRef)

const margin = computed<Margin>(() => ({top: 16, right: 16, bottom: 32, left: 48, ...props.margin}))
const innerWidth = computed(() => Math.max(width.value - margin.value.left - margin.value.right, 0))
const innerHeight = computed(() => Math.max(props.height - margin.value.top - margin.value.bottom, 0))

// --- series visibility (legend toggling) -----------------------------------
const hiddenIds = ref<Set<string>>(new Set())
const toggleSeries = (id: string) => {
  const next = new Set(hiddenIds.value)
  next.has(id) ? next.delete(id) : next.add(id)
  hiddenIds.value = next
  emit('update:hiddenSeries', Array.from(next))
}
const visibleSeries = computed(() => props.series.filter((s) => !hiddenIds.value.has(s.id)))

const resolveColor = (id: string): string => {
  const idx = props.series.findIndex((s) => s.id === id)
  const s = props.series[idx]
  return s?.color ?? props.colors[idx % props.colors.length]
}

// --- x domain / scale --------------------------------------------------------
const xNumeric = (x: XValue): number => (props.xScaleType === 'time' ? (x as Date).getTime() : Number(x))

const fullXDomain = computed<[number, number]>(() => {
  let min = Infinity
  let max = -Infinity

  visibleSeries.value.forEach((s) =>
      s.points.forEach((p) => {
        const v = xNumeric(p.x)

        if (v < min) min = v
        if (v > max) max = v
      }),
  )

  if (!isFinite(min)) {
    return [0, 1]
  }

  // A single point needs a symmetric domain so that it appears centered.
  if (min === max) {
    if (props.xScaleType === 'time' && props.xTimeUnit) {
      const end = addTimeUnit(
          new Date(min),
          props.xTimeUnit,
      ).getTime()

      return [min, end]
    }

    return [min - 1, max + 1]
  }


  if (
      props.xScaleType === 'time' &&
      props.extendXDomain === 'time-unit' &&
      props.xTimeUnit
  ) {
    max = addTimeUnit(new Date(max), props.xTimeUnit).getTime()
  }


  return [min, max]
})

// --- zoom state ---------------------------------------------------------------
const zoomDomain = ref<[number, number] | null>(null)
const isZoomed = computed(() => zoomDomain.value !== null)
const xDomain = computed<[number, number]>(() => zoomDomain.value ?? fullXDomain.value)

const clampSpan = (span: number): number => {
  const fullSpan = fullXDomain.value[1] - fullXDomain.value[0] || 1
  const minSpan = fullSpan * props.minZoomSpanRatio
  return Math.min(Math.max(span, minSpan), fullSpan)
}

const applyZoom = (d0: number, d1: number) => {
  const [fd0, fd1] = fullXDomain.value
  const span = clampSpan(d1 - d0)
  let newD0 = Math.max(Math.min(d0, d1), fd0)
  let newD1 = newD0 + span
  if (newD1 > fd1) {
    newD1 = fd1
    newD0 = Math.max(fd1 - span, fd0)
  }
  // snapping back to (roughly) the full domain clears the zoom instead of a no-op window
  zoomDomain.value = span >= (fd1 - fd0) * 0.999 ? null : [newD0, newD1]
  emit('zoomChange', zoomDomain.value)
}

const resetZoom = () => {
  if (!isZoomed.value) return
  zoomDomain.value = null
  emit('zoomChange', null)
}

// --- brush-drag zoom (mouse) ---------------------------------------------------
const isBrushing = ref(false)
const brushStartPx = ref<number | null>(null)
const brushCurrentPx = ref<number | null>(null)

const pxToDomain = (px: number): number => {
  const [d0, d1] = xDomain.value
  return d0 + (Math.min(Math.max(px, 0), innerWidth.value) / (innerWidth.value || 1)) * (d1 - d0)
}

const onMouseDown = (e: MouseEvent) => {
  if (!props.zoomable || !plotRef.value) return
  const rect = plotRef.value.getBoundingClientRect()
  isBrushing.value = true
  brushStartPx.value = e.clientX - rect.left
  brushCurrentPx.value = brushStartPx.value
}

const onMouseUp = () => {
  if (!isBrushing.value) return
  const [px0, px1] = [brushStartPx.value, brushCurrentPx.value]
  isBrushing.value = false
  brushStartPx.value = null
  brushCurrentPx.value = null
  if (px0 === null || px1 === null || Math.abs(px1 - px0) < 6) return // treat as a plain click, not zoom
  applyZoom(pxToDomain(Math.min(px0, px1)), pxToDomain(Math.max(px0, px1)))
}

const onDblClick = () => {
  resetZoom()
}

// --- wheel zoom (mouse/trackpad) -----------------------------------------------
const onWheel = (e: WheelEvent) => {
  if (!props.zoomable || !plotRef.value) return
  e.preventDefault()
  const rect = plotRef.value.getBoundingClientRect()
  const pointerDomain = pxToDomain(e.clientX - rect.left)
  const [d0, d1] = xDomain.value
  const factor = e.deltaY > 0 ? 1.15 : 1 / 1.15 // scroll down = zoom out, up = zoom in
  const newSpan = clampSpan((d1 - d0) * factor)
  const ratio = (pointerDomain - d0) / (d1 - d0 || 1)
  applyZoom(pointerDomain - newSpan * ratio, pointerDomain - newSpan * ratio + newSpan)
}

// --- pinch zoom (touch) ---------------------------------------------------------
let pinchStartDist: number | null = null
let pinchStartDomain: [number, number] | null = null

const touchDistance = (touches: TouchList): number => {
  const [a, b] = [touches[0], touches[1]]
  return Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY)
}

const onTouchStart = (e: TouchEvent) => {
  if (props.zoomable && e.touches.length === 2) {
    pinchStartDist = touchDistance(e.touches)
    pinchStartDomain = xDomain.value
  }
}

const onTouchEnd = (e: TouchEvent) => {
  if (e.touches.length < 2) {
    pinchStartDist = null
    pinchStartDomain = null
  }
  if (e.touches.length === 0) onLeave()
}

const xScaleFn = computed(() => {
  const [d0, d1] = xDomain.value
  const scale = linearScale([d0, d1], [0, innerWidth.value])
  return (x: XValue) => scale(xNumeric(x))
})

const xBucketEndPx = (x: XValue): number | null => {
  if (props.xScaleType !== 'time' || !props.xTimeUnit) {
    return null
  }

  const end = addTimeUnit(
      new Date(xNumeric(x)),
      props.xTimeUnit,
  )

  return xScaleFn.value(end)
}

// Ideal number of x ticks: explicit prop wins, otherwise derived from available width
// (~84px per label) so density adapts on resize and, more importantly, on zoom.
const idealXTickCount = computed(() => props.xTicksCount ?? Math.max(2, Math.floor(innerWidth.value / 84)))

const formatDefault = (v: number | Date, unit?: TimeUnit): string => {
  if (v instanceof Date) {
    switch (unit) {
      case 'second':
      case 'minute':
      case 'hour':
        return v.toLocaleTimeString('fr-FR', {hour: '2-digit', minute: '2-digit'})
      case 'month':
        return v.toLocaleDateString('fr-FR', {month: 'short', year: '2-digit'})
      case 'year':
        return v.toLocaleDateString('fr-FR', {year: 'numeric'})
      default: // day / week
        return v.toLocaleDateString('fr-FR', {day: '2-digit', month: 'short'})
    }
  }
  return String(Math.round(v * 100) / 100)
}

const xTicksDisplay = computed(() => {
  const [d0, d1] = xDomain.value

  if (props.xScaleType === 'time') {
    const ticks = niceTimeTicks(
        d0,
        d1,
        idealXTickCount.value,
        props.xTimeUnit,
    ).map((tick) => ({
      px: xScaleFn.value(new Date(tick.value)),
      label: props.xFormat
          ? props.xFormat(new Date(tick.value))
          : formatDefault(new Date(tick.value), tick.unit),
    }))
    // A label can repeat when the calendar step is finer than what the formatter
    // actually shows (e.g., hourly ticks under a day-only xFormat, once zoomed
    // in) — drop the repeats first, then thin out anything still visually close.
    return dedupeByPixelGap(dedupeByLabel(ticks))
  }
})

// --- y domain / scale --------------------------------------------------------
const yDomainResolved = computed<[number, number]>(() => {
  if (props.yDomain) return props.yDomain
  let min = Infinity
  let max = -Infinity
  visibleSeries.value.forEach((s) =>
      s.points.forEach((p) => {
        if (p.y < min) min = p.y
        if (p.y > max) max = p.y
      }),
  )
  if (!isFinite(min)) {
    min = 0
    max = 1
  }
  if (props.includeZero) {
    min = Math.min(min, 0)
    max = Math.max(max, 0)
  }
  if (min === max) {
    min -= 1
    max += 1
  }
  return [min, max]
})

const yTicksValues = computed(() => niceTicks(yDomainResolved.value[0], yDomainResolved.value[1], props.yTicksCount))

const yScaleFn = computed(() => {
  const ticks = yTicksValues.value
  const d0 = ticks[0]
  const d1 = ticks[ticks.length - 1]
  return linearScale([d0, d1], [innerHeight.value, 0])
})

// --- pixel-space series, exposed to concrete chart components ---------------
const seriesWithPixels = computed<PixelSeries[]>(() =>
    visibleSeries.value.map((s) => ({
      ...s,
      color: s.color ?? resolveColor(s.id),
      pixelPoints: s.points.map((p) => ({
        px: xScaleFn.value(p.x),
        py: yScaleFn.value(p.y),
        point: p,
      })),
    })),
)

// --- hover / crosshair / tooltip ---------------------------------------------
const xUnion = computed(() => {
  const seen = new Map<number, XValue>()
  visibleSeries.value.forEach((s) =>
      s.points.forEach((p) => {
        const key = xNumeric(p.x)
        if (!seen.has(key)) seen.set(key, p.x)
      }),
  )
  return [...seen.entries()].sort((a, b) => a[0] - b[0]).map(([key, x]) => ({key, x}))
})

const activeIndex = ref<number | null>(null)

const nearestIndexFromPixel = (px: number): number | null => {
  if (xUnion.value.length === 0) return null
  let nearest = 0
  let nearestDist = Infinity
  xUnion.value.forEach((entry, i) => {
    const d = Math.abs(xScaleFn.value(entry.x) - px)
    if (d < nearestDist) {
      nearestDist = d
      nearest = i
    }
  })
  return nearest
}

const handlePointer = (clientX: number) => {
  if (!plotRef.value) return
  const rect = plotRef.value.getBoundingClientRect()
  const idx = nearestIndexFromPixel(clientX - rect.left)
  if (idx === null) return
  activeIndex.value = idx
  emit('pointHover', {index: idx, x: xUnion.value[idx].x})
}

const onMouseMove = (e: MouseEvent) => {
  if (isBrushing.value && plotRef.value) {
    const rect = plotRef.value.getBoundingClientRect()
    brushCurrentPx.value = Math.min(Math.max(e.clientX - rect.left, 0), innerWidth.value)
    return
  }
  handlePointer(e.clientX)
}
const onTouchMove = (e: TouchEvent) => {
  if (e.touches.length === 2 && props.zoomable && pinchStartDist && pinchStartDomain) {
    e.preventDefault()
    const dist = touchDistance(e.touches)
    const ratio = pinchStartDist / (dist || 1)
    const [d0, d1] = pinchStartDomain
    const span = clampSpan((d1 - d0) * ratio)
    const mid = (d0 + d1) / 2
    applyZoom(mid - span / 2, mid + span / 2)
    return
  }
  const touch = e.touches[0]
  if (touch) handlePointer(touch.clientX)
}
const onLeave = () => {
  if (isBrushing.value) {
    isBrushing.value = false
    brushStartPx.value = null
    brushCurrentPx.value = null
  }
  activeIndex.value = null
  emit('pointLeave')
}

const activeItems = computed<ActiveItem[]>(() => {
  if (activeIndex.value === null) return []
  const targetKey = xUnion.value[activeIndex.value].key
  const items: ActiveItem[] = []
  seriesWithPixels.value.forEach((s) => {
    const found = s.pixelPoints.find((pp) => xNumeric(pp.point.x) === targetKey)
    if (found) items.push({series: s, px: found.px, py: found.py, point: found.point})
  })
  return items
})

const crosshairX = computed(() => (activeIndex.value !== null ? xScaleFn.value(xUnion.value[activeIndex.value].x) : 0))

const tooltipStyle = computed(() => {
  if (activeIndex.value === null) return {}
  const left = margin.value.left + crosshairX.value
  const clampedLeft = Math.min(Math.max(left, 90), Math.max(width.value - 90, 90))
  return {
    left: `${clampedLeft}px`,
    top: `${margin.value.top + 4}px`,
    transform: 'translate(-50%, 0)',
  }
})

defineExpose({xScaleFn, yScaleFn, seriesWithPixels})
</script>

<template>
  <div class="w-full">
    <div ref="containerRef" class="relative w-full" :style="{ height: `${height}px` }">
      <svg :width="width" :height="height" class="block overflow-visible">
        <g :transform="`translate(${margin.left},${margin.top})`">
          <!-- grid -->
          <g v-if="showGrid">
            <line
                v-for="t in yTicksValues"
                :key="`grid-y-${t}`"
                :x1="0"
                :x2="innerWidth"
                :y1="yScaleFn(t)"
                :y2="yScaleFn(t)"
                class="stroke-zinc-200 dark:stroke-white/5"
                stroke-width="1"
            />
            <line
                v-for="(tick, i) in xTicksDisplay"
                :key="`grid-x-${i}`"
                :x1="tick.px"
                :x2="tick.px"
                :y1="0"
                :y2="innerHeight"
                class="stroke-zinc-200 dark:stroke-white/5"
                stroke-width="1"
            />
          </g>

          <!-- y axis labels -->
          <g v-if="showYAxis">
            <text
                v-for="t in yTicksValues"
                :key="`yl-${t}`"
                :x="-8"
                :y="yScaleFn(t)"
                text-anchor="end"
                dominant-baseline="middle"
                class="fill-zinc-400 dark:fill-zinc-500 text-[11px] tabular-nums"
            >{{ yFormat ? yFormat(t) : t }}
            </text>
          </g>

          <!-- x axis labels -->
          <g v-if="showXAxis">
            <text
                v-for="(tick, i) in xTicksDisplay"
                :key="`xl-${i}`"
                :x="tick.px"
                :y="innerHeight + 20"
                text-anchor="middle"
                class="fill-zinc-400 dark:fill-zinc-500 text-[11px]"
            >{{ tick.label }}
            </text>
          </g>

          <!-- clip region so zoomed content doesn't overflow the plot area -->
          <defs>
            <clipPath :id="clipId">
              <rect :x="0" :y="0" :width="innerWidth" :height="innerHeight"/>
            </clipPath>
          </defs>

          <!-- concrete chart marks (lines, bars, arcs…) -->
          <g :clip-path="`url(#${clipId})`">
            <slot
                :inner-width="innerWidth"
                :inner-height="innerHeight"
                :margin="margin"
                :x-scale="xScaleFn"
                :y-scale="yScaleFn"
                :series="seriesWithPixels"
                :active-index="activeIndex"
                :active-items="activeItems"
                :xBucketEndPx="xBucketEndPx"
            />
          </g>

          <!-- brush selection while dragging -->
          <rect
              v-if="isBrushing && brushStartPx !== null && brushCurrentPx !== null"
              :x="Math.min(brushStartPx, brushCurrentPx)"
              :y="0"
              :width="Math.abs(brushCurrentPx - brushStartPx)"
              :height="innerHeight"
              class="fill-blue-500/10 stroke-blue-500/50"
              stroke-width="1"
          />

          <!-- crosshair -->
          <line
              v-if="activeIndex !== null && showTooltip && !isBrushing"
              :x1="crosshairX"
              :x2="crosshairX"
              :y1="0"
              :y2="innerHeight"
              class="stroke-zinc-300 dark:stroke-white/10"
              stroke-dasharray="4 4"
          />

          <!-- interaction surface -->
          <rect
              ref="plotRef"
              :width="innerWidth"
              :height="innerHeight"
              fill="transparent"
              :class="zoomable ? 'cursor-crosshair' : ''"
              @mousemove="onMouseMove"
              @mouseleave="onLeave"
              @mousedown="onMouseDown"
              @mouseup="onMouseUp"
              @dblclick="onDblClick"
              @wheel="onWheel"
              @touchstart="onTouchStart"
              @touchmove="onTouchMove"
              @touchend="onTouchEnd"
          />
        </g>
      </svg>

      <!-- tooltip -->
      <Transition
          enter-active-class="transition duration-100 ease-out"
          enter-from-class="opacity-0 scale-95"
          enter-to-class="opacity-100 scale-100"
          leave-active-class="transition duration-75 ease-in"
          leave-from-class="opacity-100 scale-100"
          leave-to-class="opacity-0 scale-95"
      >
        <div v-if="activeIndex !== null && showTooltip" class="pointer-events-none absolute z-10" :style="tooltipStyle">
          <slot name="tooltip" :items="activeItems" :x="xUnion[activeIndex]?.x">
            <div class="rounded-xl border border-zinc-200 dark:border-white/10 bg-white/95 dark:bg-zinc-900/95
                        backdrop-blur-xl shadow-lg px-3 py-2 min-w-36">
              <p class="text-xs font-medium text-zinc-900 dark:text-white mb-1.5">
                {{ xFormat ? xFormat(xUnion[activeIndex]?.x) : formatDefault(xUnion[activeIndex]?.x as any) }}
              </p>
              <div v-for="item in activeItems" :key="item.series.id" class="flex items-center gap-2 py-0.5">
                <span class="w-2 h-2 rounded-full shrink-0" :style="{ background: item.series.color }"/>
                <span class="text-xs text-zinc-500 dark:text-zinc-400 truncate">{{ item.series.label }}</span>
                <span class="ml-auto text-xs font-mono tabular-nums text-zinc-900 dark:text-white">
                  {{ yFormat ? yFormat(item.point.y) : item.point.y }}
                </span>
              </div>
            </div>
          </slot>
        </div>
      </Transition>

      <!-- empty state -->
      <p
          v-if="series.length === 0"
          class="absolute inset-0 flex items-center justify-center text-sm text-zinc-400 dark:text-zinc-500"
      >
        {{ emptyLabel }}
      </p>

      <!-- reset zoom -->
      <Transition
          enter-active-class="transition duration-150 ease-out"
          enter-from-class="opacity-0 scale-95"
          enter-to-class="opacity-100 scale-100"
          leave-active-class="transition duration-100 ease-in"
          leave-from-class="opacity-100 scale-100"
          leave-to-class="opacity-0 scale-95"
      >
        <button
            v-if="zoomable && isZoomed"
            type="button"
            @click="resetZoom"
            class="absolute top-2 right-2 z-10 flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded-full
                   bg-zinc-900 text-white hover:opacity-80 transition"
        >
          <LucideDynamicIcon name="fullscreen" :size="16"/>
          Reset zoom
        </button>
      </Transition>
    </div>

    <!-- legend -->
    <div v-if="showLegend && series.length > 0" class="flex flex-wrap gap-x-4 gap-y-1.5 mt-3 px-1">
      <button
          v-for="s in series"
          :key="s.id"
          type="button"
          @click="toggleSeries(s.id)"
          class="flex items-center gap-1.5 text-xs font-medium transition-colors"
          :class="hiddenIds.has(s.id)
            ? 'text-zinc-300 dark:text-zinc-600 line-through decoration-1'
            : 'text-zinc-600 dark:text-zinc-300 hover:text-zinc-900 dark:hover:text-white'"
      >
        <span
            class="w-2.5 h-2.5 rounded-full shrink-0"
            :style="{ background: hiddenIds.has(s.id) ? '#d4d4d8' : resolveColor(s.id) }"
        />
        {{ s.label }}
      </button>
    </div>
  </div>
</template>