<script setup lang="ts">
import LineChart from "@components/charts/LineChart.vue";
import {onMounted, ref} from "vue";
import {type ChartSeries, normalizeCategorySeries} from "@utils/charts";
import {useAnalyticsStore} from "@stores/analytics.ts";

const series = ref<ChartSeries[]>([]);
const analyticsStore = useAnalyticsStore();

onMounted(async () => {
  await analyticsStore.fetchCategoryAnalytics();
  series.value = normalizeCategorySeries(analyticsStore.series);
})

const yFormat = (v: number) => v.toLocaleString('fr-FR', {style: 'currency', currency: 'EUR', maximumFractionDigits: 0})
const xFormat = (v: Date) => v.toLocaleDateString('fr-FR', {day: '2-digit', month: 'short'})
</script>

<template>
  <div class="flex flex-col gap-6">
    <div class="flex items-center justify-between">
      <h1 class="font-display text-2xl font-semibold text-zinc-900 dark:text-white">Categories</h1>
    </div>

    <LineChart :series="series"
               :height="320"
               :y-format="yFormat"
               :x-format="xFormat"
               :show-area="true"
               :smooth="true"
               :show-legend="true"
               :margin="{top: 20, right: 20, bottom: 50, left: 50}"
               :zoomable="true"
    />
  </div>
</template>

<style scoped></style>