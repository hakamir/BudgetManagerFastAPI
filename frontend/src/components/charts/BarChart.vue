<script setup lang="ts">
import {computed} from 'vue'
import BaseChart from './BaseChart.vue'
import {buildBars, computeStackedYDomain, isBarActive, xNumericFor} from '@utils/charts/bars'
import type {BarChartMode, ChartSeries, Margin, ScaleType, XValue} from '@utils/charts/types'
import type {TimeUnit} from "@utils/charts";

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
      xTimeUnit?: TimeUnit
      xFormat?: (value: Date) => string
      yFormat?: (value: number) => string
      extendXDomain?: 'time-unit'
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
      xTimeUnit: 'day',
    },
)

const emit = defineEmits<{
  (e: 'pointHover', payload: { index: number; x: XValue }): void
  (e: 'pointLeave'): void
}>()

const xFormatForBase = computed(() => (props.xFormat ? (v: XValue) => props.xFormat!(v as Date) : undefined))

// BaseChart derives its default y domain from individual point values; stacked
// bars need it to cover the summed total at each x position instead.
const stackedYDomain = computed<[number, number] | undefined>(() =>
    props.mode === 'stacked' && !props.yDomain
        ? computeStackedYDomain(props.series, props.xScaleType, props.includeZero)
        : props.yDomain,
)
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
      :x-time-unit="xTimeUnit"
      :x-format="xFormatForBase"
      :y-format="yFormat"
      :extend-x-domain="extendXDomain"
      :empty-label="emptyLabel"
      :zoomable="zoomable"
      :min-zoom-span-ratio="minZoomSpanRatio"
      @point-hover="(p) => emit('pointHover', p)"
      @point-leave="() => emit('pointLeave')"
  >
    <template #default="{ series: pxSeries, xScale, yScale, activeItems }">
      <rect
          v-for="bar in buildBars(pxSeries, yScale, xScale, mode, barGap, xTimeUnit)"
          :key="`${bar.series.id}-${xNumericFor(xScaleType, bar.pixelPoint.point.x)}`"
          :x="bar.x"
          :y="bar.y"
          :width="bar.width"
          :height="bar.height"
          :fill="bar.series.color"
          :rx="barRadius"
          :opacity="activeItems.length === 0 || isBarActive(bar, activeItems, xScaleType) ? 1 : 0.55"
      />
    </template>

    <template v-if="$slots.tooltip" #tooltip="slotProps">
      <slot name="tooltip" v-bind="slotProps"/>
    </template>
  </BaseChart>
</template>