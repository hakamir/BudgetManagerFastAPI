<script setup lang="ts">
import LineChart from "@components/charts/LineChart.vue";
import {computed, onMounted} from "vue";
import {type CategoryAnalyticsChart, normalizeCategorySeries} from "@utils/charts";
import {useAnalyticsStore} from "@stores/analytics.ts";
import SlidingTabs from "@components/SlidingTabs.vue";
import type {Granularity} from "@api/analytics.ts";

const analyticsStore = useAnalyticsStore();

onMounted(async () => {
  await analyticsStore.fetchCategoryAnalytics();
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
}

const charts = computed<CategoryAnalyticsChart[]>(() =>
    (analyticsStore.groups ?? []).map((group, index) => ({
      id: group.public_id,
      label: group.name,
      series: normalizeCategorySeries(group, {colorOffset: index}),
    }))
)

</script>

<template>
  <div class="h-full min-h-0 flex flex-col gap-6">
    <!-- Header -->
    <div class="flex items-center justify-between">
      <h1 class="font-display text-2xl font-semibold text-zinc-900 dark:text-white">
        Categories
      </h1>
    </div>

    <!-- Granularity -->
    <div class="flex">
      <SlidingTabs
          :items="granularity"
          :model-value="selectedGranularity"
          @update:model-value="handleGranularityChange"
          :empty-label="''"
      />
    </div>

    <!-- Charts scroll area -->
    <div class="flex-1 min-h-0 overflow-y-auto custom-scrollbar rounded-2xl border border-zinc-200
    dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-1">
      <div class="flex flex-col gap-8 pr-2">
        <div
            v-for="chart in charts"
            :key="chart.id"
            class="flex flex-col gap-8"
        >
          <h2 class="font-display text-xl font-semibold text-zinc-900 dark:text-white">
            {{ chart.label }}
          </h2>
          <div class="flex gap-8">
            <LineChart
                :series="chart.series"
                :height="320"
                :y-format="yFormat"
                :x-format="xFormat"
                :show-area="true"
                :curve="'step'"
                :show-legend="true"
                :margin="{top: 20, right: 20, bottom: 50, left: 50}"
                :zoomable="true"
                :showDots="'always'"
                :min-zoom-span-ratio="0.20"
            />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped></style>