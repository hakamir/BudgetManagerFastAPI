<script setup lang="ts">
import {computed, ref} from 'vue'
import {useElementSize} from '@composables/useElementSize'
import {linearScale, niceTicks, niceTimeTicks} from '@utils/charts/scales'
import type {ChartSeries, Margin, PixelSeries, ScaleType, XValue, ActiveItem} from '@utils/charts/types'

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
      xFormat?: (value: XValue) => string
      yFormat?: (value: number) => string
      emptyLabel?: string
    }>(),
    {
      height: 320,
      margin: () => ({top: 16, right: 16, bottom: 32, left: 48}),
      xScaleType: 'linear',
      includeZero: true,
      yDomain: undefined,
      xTicksCount: 5,
      yTicksCount: 5,
      showGrid: true,
      showXAxis: true,
      showYAxis: true,
      showLegend: true,
      showTooltip: true,
      colors: () => ['#2563eb', '#10b981', '#f97316', '#8b5cf6', '#ec4899', '#06b6d4', '#f59e0b', '#ef4444'],
      xFormat: undefined,
      yFormat: undefined,
      emptyLabel: 'Aucune donnée pour cette période.',
    },
)

const emit = defineEmits<{
  (e: 'pointHover', payload: { index: number; x: XValue }): void
  (e: 'pointLeave'): void
  (e: 'update:hiddenSeries', ids: string[]): void
}>()

const containerRef = ref<HTMLElement | null>(null)
const plotRef = ref<SVGRectElement | null>(null)
const {width} = useElementSize(containerRef)

const margin = computed<Margin>(() => ({top: 16, right: 16, bottom: 32, left: 48, ...props.margin}))
const innerWidth = computed(() => Math.max(width.value - margin.value.left - margin.value.right, 0))
const innerHeight = computed(() => Math.max(props.height - margin.value.top - margin.value.bottom, 0))

// --- series visibility (legend toggling) -----------------------------------
const hiddenIds = ref<Set<string>>(new Set())

function toggleSeries(id: string) {
  const next = new Set(hiddenIds.value)
  next.has(id) ? next.delete(id) : next.add(id)
  hiddenIds.value = next
  emit('update:hiddenSeries', Array.from(next))
}

const visibleSeries = computed(() => props.series.filter((s) => !hiddenIds.value.has(s.id)))

function resolveColor(id: string): string {
  const idx = props.series.findIndex((s) => s.id === id)
  const s = props.series[idx]
  return s?.color ?? props.colors[idx % props.colors.length]
}

// --- x domain / scale --------------------------------------------------------
function xNumeric(x: XValue): number {
  return props.xScaleType === 'time' ? (x as Date).getTime() : Number(x)
}

const xDomain = computed<[number, number]>(() => {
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
    min = 0
    max = 1
  }
  return [min, max]
})

const xScaleFn = computed(() => {
  const [d0, d1] = xDomain.value
  const scale = linearScale([d0, d1], [0, innerWidth.value])
  return (x: XValue) => scale(xNumeric(x))
})

const xTicksDisplay = computed(() => {
  const [d0, d1] = xDomain.value
  const raw =
      props.xScaleType === 'time'
          ? niceTimeTicks(d0, d1, props.xTicksCount)
          : niceTicks(d0, d1, props.xTicksCount).filter((t) => t >= d0 && t <= d1)
  return raw.map((v) => ({
    px: xScaleFn.value(props.xScaleType === 'time' ? new Date(v) : v),
    label: props.xFormat ? props.xFormat(props.xScaleType === 'time' ? new Date(v) : v) : formatDefault(v),
  }))
})

function formatDefault(v: number | Date): string {
  if (v instanceof Date) return v.toLocaleDateString('fr-FR', {day: '2-digit', month: 'short'})
  return String(Math.round(v * 100) / 100)
}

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

function nearestIndexFromPixel(px: number): number | null {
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

function handlePointer(clientX: number) {
  if (!plotRef.value) return
  const rect = plotRef.value.getBoundingClientRect()
  const idx = nearestIndexFromPixel(clientX - rect.left)
  if (idx === null) return
  activeIndex.value = idx
  emit('pointHover', {index: idx, x: xUnion.value[idx].x})
}

function onMouseMove(e: MouseEvent) {
  handlePointer(e.clientX)
}

function onTouchMove(e: TouchEvent) {
  const touch = e.touches[0]
  if (touch) handlePointer(touch.clientX)
}

function onLeave() {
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
                :key="`grid-${t}`"
                :x1="0"
                :x2="innerWidth"
                :y1="yScaleFn(t)"
                :y2="yScaleFn(t)"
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

          <!-- concrete chart marks (lines, bars, arcs…) -->
          <slot
              :inner-width="innerWidth"
              :inner-height="innerHeight"
              :margin="margin"
              :x-scale="xScaleFn"
              :y-scale="yScaleFn"
              :series="seriesWithPixels"
              :active-index="activeIndex"
              :active-items="activeItems"
          />

          <!-- crosshair -->
          <line
              v-if="activeIndex !== null && showTooltip"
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
              @mousemove="onMouseMove"
              @mouseleave="onLeave"
              @touchmove="onTouchMove"
              @touchend="onLeave"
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
                        backdrop-blur-xl shadow-lg px-3 py-2 min-w-[9rem]">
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