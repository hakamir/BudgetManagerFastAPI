<script setup lang="ts">
import {computed} from 'vue'
import BaseChart from './BaseChart.vue'
import type {
  ActiveItem,
  ChartSeries,
  Margin,
  PixelSeries,
  ScaleType,
  XValue,
} from '@utils/charts/types'

type BarChartMode = 'grouped' | 'stacked'

interface BarDatum {
  series: PixelSeries
  pixelPoint: PixelSeries['pixelPoints'][number]
  x: number
  y: number
  width: number
  height: number
}

const props = withDefaults(
    defineProps<{
      series: ChartSeries[]
      height?: number
      margin?: Partial<Margin>
      xScaleType?: ScaleType
      mode?: BarChartMode
      barGap?: number
      barRadius?: number
      includeZero?: boolean
      yDomain?: [number, number]
      xTicksCount?: number
      yTicksCount?: number
      showGrid?: boolean
      showLegend?: boolean
      xFormat?: (value: Date) => string
      yFormat?: (value: number) => string
      emptyLabel?: string
      zoomable?: boolean
      minZoomSpanRatio?: number
    }>(),
    {
      height: 320,
      xScaleType: 'time',
      mode: 'grouped',
      barGap: 4,
      barRadius: 3,
      includeZero: true,
    },
)

const emit = defineEmits<{
  (e: 'pointHover', payload: { index: number; x: XValue }): void
  (e: 'pointLeave'): void
}>()

const xNumeric = (x: XValue): number => {
  return props.xScaleType === 'time' ? (x as Date).getTime() : Number(x)
}

const xFormatForBase = computed(() =>
    props.xFormat
        ? (v: XValue) => props.xFormat!(v as Date)
        : undefined,
)

/**
 * Calculates the Y domain required by a stacked bar chart.
 *
 * BaseChart normally calculates its Y domain from individual point values.
 * For stacked bars, however, the relevant value is the sum of the series
 * at each X position.
 */
const stackedYDomain = computed<[number, number] | undefined>(() => {
  if (props.mode !== 'stacked' || props.yDomain) {
    return props.yDomain
  }

  const totals = new Map<number, number>()

  for (const series of props.series) {
    for (const point of series.points) {
      const key = xNumeric(point.x)
      totals.set(key, (totals.get(key) ?? 0) + point.y)
    }
  }

  if (totals.size === 0) {
    return undefined
  }

  let max = Math.max(...totals.values())

  if (props.includeZero) {
    max = Math.max(max, 0)
  }

  if (max === 0) {
    max = 1
  }

  return [0, max]
})

/**
 * Returns the X position of every distinct data point.
 */
const getXPositions = (pxSeries: PixelSeries[]) => {
  const positions = new Map<number, number>()

  for (const series of pxSeries) {
    for (const pixelPoint of series.pixelPoints) {
      const key = xNumeric(pixelPoint.point.x)

      if (!positions.has(key)) {
        positions.set(key, pixelPoint.px)
      }
    }
  }

  return positions
}

/**
 * Calculates a sensible width for a group of bars.
 *
 * The width is based on the distance between X values so that bars
 * continue to look reasonable when the chart is zoomed.
 */
const getGroupWidth = (pxSeries: PixelSeries[]): number => {
  const positions = [...getXPositions(pxSeries).values()].sort((a, b) => a - b)

  if (positions.length < 2) {
    return 40
  }

  let minDistance = Infinity

  for (let i = 1; i < positions.length; i++) {
    const distance = positions[i] - positions[i - 1]

    if (distance > 0) {
      minDistance = Math.min(minDistance, distance)
    }
  }

  if (!isFinite(minDistance)) {
    return 40
  }

  return Math.min(minDistance * 0.8, 80)
}

const buildGroupedBars = (
    pxSeries: PixelSeries[],
    yScale: (value: number) => number,
): BarDatum[] => {
  if (pxSeries.length === 0) {
    return []
  }

  const positions = getXPositions(pxSeries)
  const groupWidth = getGroupWidth(pxSeries)

  const seriesCount = pxSeries.length
  const gap = props.barGap
  const barWidth = Math.max(
      1,
      (groupWidth - gap * (seriesCount - 1)) / seriesCount,
  )

  const bars: BarDatum[] = []
  const zeroY = yScale(0)

  pxSeries.forEach((series, seriesIndex) => {
    for (const pixelPoint of series.pixelPoints) {
      const key = xNumeric(pixelPoint.point.x)
      const center = positions.get(key)

      if (center === undefined) {
        continue
      }

      const valueY = yScale(pixelPoint.point.y)

      bars.push({
        series,
        pixelPoint,
        x: center
            - groupWidth / 2
            + seriesIndex * (barWidth + gap),
        y: Math.min(valueY, zeroY),
        width: barWidth,
        height: Math.abs(zeroY - valueY),
      })
    }
  })

  return bars
}

const buildStackedBars = (
    pxSeries: PixelSeries[],
    yScale: (value: number) => number,
): BarDatum[] => {
  if (pxSeries.length === 0) {
    return []
  }

  const positions = getXPositions(pxSeries)
  const groupWidth = getGroupWidth(pxSeries)

  const totals = new Map<number, number>()
  const bars: BarDatum[] = []

  for (const series of pxSeries) {
    for (const pixelPoint of series.pixelPoints) {
      const key = xNumeric(pixelPoint.point.x)
      const current = totals.get(key) ?? 0
      const next = current + pixelPoint.point.y

      totals.set(key, next)

      const center = positions.get(key)

      if (center === undefined) {
        continue
      }

      const startY = yScale(current)
      const endY = yScale(next)

      bars.push({
        series,
        pixelPoint,
        x: center - groupWidth / 2,
        y: Math.min(startY, endY),
        width: groupWidth,
        height: Math.abs(startY - endY),
      })
    }
  }

  return bars
}

const buildBars = (
    pxSeries: PixelSeries[],
    yScale: (value: number) => number,
): BarDatum[] => {
  if (props.mode === 'stacked') {
    return buildStackedBars(pxSeries, yScale)
  }

  return buildGroupedBars(pxSeries, yScale)
}

const isBarActive = (
    bar: BarDatum,
    activeItems: ActiveItem[],
): boolean => {
  const key = xNumeric(bar.pixelPoint.point.x)

  return activeItems.some(
      (item) =>
          item.series.id === bar.series.id
          && xNumeric(item.point.x) === key,
  )
}
</script>

<template>
  <BaseChart
      :series="series"
      :height="height"
      :margin="margin"
      :x-scale-type="xScaleType"
      :include-zero="includeZero"
      :y-domain="stackedYDomain"
      :x-ticks-count="xTicksCount"
      :y-ticks-count="yTicksCount"
      :show-grid="showGrid"
      :show-legend="showLegend"
      :x-format="xFormatForBase"
      :y-format="yFormat"
      :empty-label="emptyLabel"
      :zoomable="zoomable"
      :min-zoom-span-ratio="minZoomSpanRatio"
      @point-hover="(p) => emit('pointHover', p)"
      @point-leave="() => emit('pointLeave')"
  >
    <template #default="{ series: pxSeries, yScale, activeItems }">
      <rect
          v-for="bar in buildBars(pxSeries, yScale)"
          :key="`${bar.series.id}-${xNumeric(bar.pixelPoint.point.x)}`"
          :x="bar.x"
          :y="bar.y"
          :width="bar.width"
          :height="bar.height"
          :fill="bar.series.color"
          :rx="barRadius"
          :opacity="
            activeItems.length === 0 || isBarActive(bar, activeItems)
              ? 1
              : 0.55
          "
      />
    </template>

    <template v-if="$slots.tooltip" #tooltip="slotProps">
      <slot name="tooltip" v-bind="slotProps"/>
    </template>
  </BaseChart>
</template>