<script setup lang="ts">
import LineChart from "@components/charts/LineChart.vue";
import {computed, onMounted, ref} from "vue";
import {type CategoryAnalyticsChart, normalizeCategorySeries} from "@utils/charts";
import {useAnalyticsStore} from "@stores/analytics.ts";
import SlidingTabs from "@components/SlidingTabs.vue";
import type {Granularity} from "@api/analytics.ts";
import DayCalendar from "@components/calendar/DayCalendar.vue";
import type {CalendarRangeChangePayload} from "@composables/calendar/useCalendarRange.ts";
import MonthCalendar from "@components/calendar/MonthCalendar.vue";
import YearCalendar from "@components/calendar/YearCalendar.vue";
import WeekCalendar from "@components/calendar/WeekCalendar.vue";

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

const onDateRangeChange = (payload: CalendarRangeChangePayload) => {
  analyticsStore.setDateFilter(payload.bookedFrom, payload.bookedTo)
}

const hiddenChartIds = ref<Set<string>>(new Set())

const toggleChart = (id: string) => {
  const next = new Set(hiddenChartIds.value)

  next.has(id)
      ? next.delete(id)
      : next.add(id)

  hiddenChartIds.value = next
}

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

    <DayCalendar v-if="selectedGranularity === 'day'"
                 :range="true"
                 v-model:booked-from="analyticsStore.bookedFrom"
                 v-model:booked-to="analyticsStore.bookedTo"
                 @change="onDateRangeChange"
                 :close-on-select="false"
                 width="12rem"
    />

    <WeekCalendar v-else-if="selectedGranularity === 'week'"
                  :range="true"
                  v-model:booked-from="analyticsStore.bookedFrom"
                  v-model:booked-to="analyticsStore.bookedTo"
                  @change="onDateRangeChange"
                  :close-on-select="false"
                  width="12rem"
    />


    <MonthCalendar v-else-if="selectedGranularity === 'month'"
                   :range="true"
                   v-model:booked-from="analyticsStore.bookedFrom"
                   v-model:booked-to="analyticsStore.bookedTo"
                   @change="onDateRangeChange"
                   :close-on-select="false"
                   width="12rem"
    />

    <YearCalendar v-else-if="selectedGranularity === 'year'"
                  :range="true"
                  v-model:booked-from="analyticsStore.bookedFrom"
                  v-model:booked-to="analyticsStore.bookedTo"
                  @change="onDateRangeChange"
                  :close-on-select="false"
                  width="12rem"
    />

    <div
        v-if="charts.length > 0"
        class="flex flex-wrap items-center gap-2"
    >
      <button
          v-for="chart in charts"
          :key="chart.id"
          type="button"
          @click="toggleChart(chart.id)"
          class="flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium
               border transition-all duration-150"
          :class="
            hiddenChartIds.has(chart.id)
                ? 'border-zinc-200 dark:border-white/10 text-zinc-400 dark:text-zinc-600'
                : 'border-zinc-300 dark:border-white/20 bg-zinc-100 dark:bg-white/10 text-zinc-700 dark:text-zinc-200'
        "
      >
        <span
            class="w-2.5 h-2.5 rounded-full shrink-0 transition-opacity"
            :style="{
                background: chart.series[0]?.color,
                opacity: hiddenChartIds.has(chart.id) ? 0.3 : 1
            }"
        />

        {{ chart.label }}
      </button>
    </div>

    <!-- Charts scroll area -->
    <div class="flex-1 min-h-0 overflow-y-auto custom-scrollbar rounded-2xl border border-zinc-200
    dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-1">
      <div class="flex flex-col gap-8 pr-2">
        <div
            v-for="chart in charts"
            v-show="!hiddenChartIds.has(chart.id)"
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
                :x-format="xFormat"
                :y-format="yFormat"
                :show-area="true"
                :curve="'step'"
                :show-legend="true"
                :margin="{top: 20, right: 20, bottom: 50, left: 50}"
                :zoomable="true"
                :showDots="'always'"
                :min-zoom-span-ratio="0.20"
                :x-time-unit="selectedGranularity"
            />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped></style>