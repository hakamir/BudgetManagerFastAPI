<script setup lang="ts">
import LineChart from "@components/charts/LineChart.vue";
import {computed, onMounted, ref} from "vue";
import {type ChartSeries, normalizeCategorySeries} from "@utils/charts";
import {useAnalyticsStore} from "@stores/analytics.ts";
import SlidingTabs from "@components/SlidingTabs.vue";
import type {Granularity} from "@api/analytics.ts";
import BarChart from "@components/charts/BarChart.vue";

const series = ref<ChartSeries[]>([]);
const analyticsStore = useAnalyticsStore();

onMounted(async () => {
  await analyticsStore.fetchCategoryAnalytics();
  series.value = normalizeCategorySeries(analyticsStore.series);
})

const granularity = [
  {id: "day", label: "Day"},
  {id: "week", label: "Week"},
  {id: "month", label: "Month"},
  {id: "year", label: "Year"},
] satisfies { id: Granularity; label: string }[]

const selectedGranularity = computed({
  get: () => analyticsStore.granularity,
  set: (v: Granularity) => analyticsStore.setGranularity(v)
})

const yFormat = (v: number) => v.toLocaleString('fr-FR', {style: 'currency', currency: 'EUR', maximumFractionDigits: 0})
const xFormat = (v: Date) => v.toLocaleDateString('fr-FR', {day: '2-digit', month: 'short'})

const handleGranularityChange = async (value: Granularity) => {
  await analyticsStore.setGranularity(value);
  series.value = normalizeCategorySeries(analyticsStore.series);
}

</script>

<template>
  <div class="flex flex-col gap-6">
    <div class="flex items-center justify-between">
      <h1 class="font-display text-2xl font-semibold text-zinc-900 dark:text-white">Categories</h1>
    </div>
    <div class="flex">
      <SlidingTabs :items="granularity"
                   :model-value="selectedGranularity"
                   @update:model-value="handleGranularityChange"
                   :empty-label="''"/>
    </div>
    <LineChart v-if="selectedGranularity === 'day' || selectedGranularity === 'week'"
               :series="series"
               :height="320"
               :y-format="yFormat"
               :x-format="xFormat"
               :show-area="true"
               :smooth="true"
               :show-legend="true"
               :margin="{top: 20, right: 20, bottom: 50, left: 50}"
               :zoomable="true"
    />
    <BarChart v-else
              :series="series"
              :height="320"
              :y-format="yFormat"
              :x-format="xFormat"
              :show-area="true"
              :smooth="true"
              :show-legend="true"
              :margin="{top: 20, right: 20, bottom: 50, left: 50}"
              :zoomable="true"
              :xTimeUnit="selectedGranularity"
              extendXDomain="time-unit"
    />
  </div>
</template>

<style scoped></style>