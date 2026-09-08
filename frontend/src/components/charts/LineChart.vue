<script setup lang="ts">
import {computed} from 'vue'
import BaseChart from './BaseChart.vue'
import {linePath, areaPath, stepLinePath} from '@utils/charts/paths'
import type {ChartSeries, Margin, ScaleType, XValue, PixelSeries} from '@utils/charts/types'
import type {TimeUnit} from "@utils/charts";

const props = withDefaults(
    defineProps<{
      series: ChartSeries[]
      height?: number
      margin?: Partial<Margin>
      xScaleType?: ScaleType
      xTimeUnit?: TimeUnit
      curve?: 'linear' | 'smooth' | 'step'
      showArea?: boolean
      areaOpacity?: number
      strokeWidth?: number
      showDots?: 'always' | 'hover' | 'never'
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
      curve: 'smooth',
      showArea: true,
      areaOpacity: 0.12,
      strokeWidth: 2,
      showDots: 'hover',
      includeZero: true,
    },
)

const emit = defineEmits<{
  (e: 'pointHover', payload: { index: number; x: XValue }): void
  (e: 'pointLeave'): void
}>()

const linePathFor = (
    s: PixelSeries,
    xBucketEndPx: (x: XValue) => number | null,
) => {
  const points = s.pixelPoints.map((pp) => ({
    x: pp.px,
    y: pp.py,
  }))

  // A single point represents the value for the whole time bucket.
  if (points.length === 1) {
    const xEnd = xBucketEndPx(s.pixelPoints[0].point.x)

    if (xEnd !== null) {
      return `M ${points[0].x} ${points[0].y} H ${xEnd}`
    }
  }

  if (props.curve === 'step') {
    return stepLinePath(points)
  }

  return linePath(points, {
    smooth: props.curve === 'smooth',
  })
}

const areaPathFor = (
    s: PixelSeries,
    innerHeight: number,
    xBucketEndPx: (x: XValue) => number | null,
) => {
  const points = s.pixelPoints.map((pp) => ({
    x: pp.px,
    y: pp.py,
  }))

  // A single point represents the value for the whole time bucket.
  if (points.length === 1) {
    const xEnd = xBucketEndPx(s.pixelPoints[0].point.x)

    if (xEnd !== null) {
      return [
        `M ${points[0].x} ${points[0].y}`,
        `H ${xEnd}`,
        `V ${innerHeight}`,
        `H ${points[0].x}`,
        'Z',
      ].join(' ')
    }
  }

  return areaPath(points, innerHeight, {
    curve: props.curve,
  })
}

// BaseChart's x-format accepts any XValue (number | string | Date) since it's
// scale-agnostic. LineChart is always time-scaled, so its own xFormat prop is
// typed as (value: Date) => string for a nicer DX — this wrapper bridges the two.
const xFormatForBase = computed(() => (props.xFormat ? (v: XValue) => props.xFormat!(v as Date) : undefined))
</script>

<template>
  <BaseChart
      :series="series"
      :height="height"
      :margin="margin"
      :x-scale-type="xScaleType"
      :x-time-unit="xTimeUnit"
      :include-zero="includeZero"
      :y-domain="yDomain"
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
    <template #default="{ series: pxSeries, innerHeight, activeItems, xBucketEndPx }">
      <g v-for="s in pxSeries" :key="s.id">
        <path
            v-if="showArea"
            :d="areaPathFor(s, innerHeight, xBucketEndPx)"
            :fill="s.color"
            :fill-opacity="areaOpacity"
            stroke="none"
        />
        <path
            :d="linePathFor(s, xBucketEndPx)"
            fill="none"
            :stroke="s.color"
            :stroke-width="strokeWidth"
            stroke-linecap="round"
            stroke-linejoin="round"
        />
        <!-- static dots, only when explicitly requested -->
        <template v-if="showDots === 'always'">
          <circle
              v-for="(pp, i) in s.pixelPoints"
              :key="i"
              :cx="pp.px"
              :cy="pp.py"
              r="3"
              :fill="s.color"
              stroke="white"
              stroke-width="1.5"
              class="dark:stroke-zinc-900"
          />
        </template>
      </g>

      <!-- hover dots: one per series, at the currently active x -->
      <template v-if="showDots !== 'never'">
        <circle
            v-for="item in activeItems"
            :key="`active-${item.series.id}`"
            :cx="item.px"
            :cy="item.py"
            r="4.5"
            :fill="item.series.color"
            stroke="white"
            stroke-width="2"
            class="dark:stroke-zinc-900"
        />
      </template>
    </template>

    <template v-if="$slots.tooltip" #tooltip="slotProps">
      <slot name="tooltip" v-bind="slotProps"/>
    </template>
  </BaseChart>
</template>