<script setup lang="ts">
import {computed, onMounted, ref, watch} from "vue";
import {useI18n} from "vue-i18n";
import {useRoute, useRouter} from "vue-router";
import {ArrowLeft} from "@lucide/vue";
import {useCategoryGroupAnalyticsStore} from "@stores/categoryGroupAnalytics.ts";
import type {Granularity} from "@api/analytics.ts";
import GranularityCalendar from "@components/calendar/GranularityCalendar.vue";
import KpiStat from "@views/dashboard/overview/category-group/components/KpiStat.vue";
import CategoryGroupChart from "@views/dashboard/overview/category-group/components/CategoryGroupChart.vue";
import CategoryDetailList from "@views/dashboard/overview/category-group/components/CategoryDetailList.vue";
import {formatMoney, formatPercentage, trendClass} from "@utils/format.ts";
import type {CalendarRangeChangePayload} from "@composables/calendar/useCalendarRange.ts";
import SlidingTabs, {type SlidingTabItem} from "@components/inputs/SlidingTabs.vue";
import {getLocale} from "@utils/locale.ts";

const {t} = useI18n();

const route = useRoute();
const router = useRouter();
const store = useCategoryGroupAnalyticsStore();

const publicId = computed(() => route.params.id as string);

const context = computed<"expenses" | "income">(() => "expenses");

const selectedCategoryIds = ref<Set<string>>(new Set());

const toggleCategory = (id: string) => {
  const next = new Set(selectedCategoryIds.value);
  if (next.has(id)) {
    next.delete(id);
  } else {
    next.add(id);
  }
  selectedCategoryIds.value = next;
};

const granularityOptions: SlidingTabItem<Granularity>[] = [
  {id: "day", label: t("common.date.day")},
  {id: "week", label: t("common.date.week")},
  {id: "month", label: t("common.date.month")},
  {id: "year", label: t("common.date.year")},
];

const handleGranularityChange = async (value: Granularity) => {
  selectedCategoryIds.value = new Set();
  await store.setGranularity(value);
};

const onRangeChange = async (payload: CalendarRangeChangePayload) => {
  console.log('payload reçu:', payload);
  selectedCategoryIds.value = new Set();
  await store.setRange(payload.bookedFrom, payload.bookedTo);
};

const load = async () => {
  await store.fetchCategoryGroupAnalytics({
    publicId: publicId.value,
    bookedFrom: (route.query.booked_from as string) ?? undefined,
    bookedTo: (route.query.booked_to as string) ?? undefined,
  });
};

onMounted(load);

watch(publicId, () => {
  selectedCategoryIds.value = new Set();
  load();
});

const goBack = () => router.push({name: "dashboard-overview"});

const formatPeriod = (date: string) =>
    new Date(`${date}T00:00:00`).toLocaleDateString(getLocale(), {
      month: "short",
      day: "numeric",
      year: "numeric",
    });

const periodStatsLabel = computed(() => {
  switch (store.granularity) {
    case "week":
      return t("common.date.week");
    case "month":
      return t("common.date.month");
    case "year":
      return t("common.date.year");
    default:
      return t("common.date.day");
  }
});

const calendarBookedFrom = ref<string | null>(store.bookedFrom);
const calendarBookedTo = ref<string | null>(store.bookedTo);

watch(() => store.bookedFrom, (v) => {
  console.log('store.bookedFrom changé →', v);
  calendarBookedFrom.value = v
});
watch(() => store.bookedTo, (v) => {
  calendarBookedTo.value = v
});
</script>

<template>
  <div class="flex flex-col gap-6">
    <!-- Header -->
    <div class="flex flex-col lg:flex-row gap-12 sm:flex-row sm:items-center sm:justify-start">
      <div class="flex items-center gap-3">
        <button type="button"
                class="flex size-9 items-center justify-center rounded-xl border border-zinc-200
                       dark:border-white/10 text-zinc-500 dark:text-zinc-400
                       hover:text-zinc-800 dark:hover:text-zinc-200 transition-colors"
                @click="goBack"
        >
          <ArrowLeft :size="16"/>
        </button>

        <div v-if="store.data" class="flex flex-col">
          <span class="text-lg font-medium text-zinc-900 dark:text-white">{{ store.data.category_group.name }}</span>
          <span class="text-xs text-zinc-400 dark:text-zinc-500">
            {{ formatPeriod(store.data.period.start) }} – {{ formatPeriod(store.data.period.end) }}</span>
        </div>
      </div>

      <div class="flex flex-col xl:flex-row items-start gap-3">
        <SlidingTabs
            :items="granularityOptions"
            :model-value="store.granularity"
            :empty-label="''"
            @update:model-value="handleGranularityChange"
        />

        <GranularityCalendar
            :granularity="store.granularity"
            v-model:booked-from="calendarBookedFrom"
            v-model:booked-to="calendarBookedTo"
            :close-on-select="true"
            @change="onRangeChange"
            width="16rem"
        />
      </div>
    </div>

    <template v-if="store.data">
      <!-- KPIs -->
      <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <KpiStat
            :label="`${t('common.financial.total')}`"
            :value="formatMoney(store.data.summary.total)"
            :hint="`${t('common.financial.transactionCount', { count: store.data.summary.transaction_count })}`"
            :trend="store.data.comparison ? formatPercentage(store.data.comparison.percentage_change) : undefined"
            :trend-class="store.data.comparison ? trendClass(store.data.comparison.percentage_change, context === 'expenses' ? 'negative_is_good' : 'positive_is_good') : undefined"
        />

        <KpiStat
            :label="`${t('dashboard.overview.categoryGroups.kpi.avgTransaction')}`"
            :value="formatMoney(store.data.summary.average_transaction)"
            :hint="store.data.summary.median_transaction !== null ? `${t('common.financial.median')} ${formatMoney(store.data.summary.median_transaction)}` : undefined"
        />

        <KpiStat
            :label="`${t('dashboard.overview.categoryGroups.kpi.averagePer')} ${periodStatsLabel}`"
            :value="formatMoney(store.data.summary.period_stats.average_period)"
            :hint="store.data.summary.period_stats.median_period !== null ? `${t('common.financial.median')} ${formatMoney(store.data.summary.period_stats.median_period)}` : undefined"
        />

        <KpiStat
            :label="`${t('dashboard.overview.categoryGroups.kpi.rangePer')} ${periodStatsLabel}`"
            :value="`${formatMoney(store.data.summary.period_stats.minimum_period)} – ${formatMoney(store.data.summary.period_stats.maximum_period)}`"
        />
      </div>

      <!-- Chart + breakdown -->
      <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div class="lg:col-span-2 rounded-2xl border border-zinc-200 dark:border-white/10
                   bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6"
        >
          <CategoryGroupChart
              :data="store.data"
              :selected-category-ids="selectedCategoryIds"
          />
        </div>

        <div class="lg:col-span-1 rounded-2xl border border-zinc-200 dark:border-white/10
                   bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-4"
        >
          <div class="flex flex-col">
            <span class="text-sm text-zinc-700 dark:text-zinc-200">{{ t('common.financial.category', 2) }}</span>
            <span class="text-xs text-zinc-400 dark:text-zinc-500">
              {{ t('dashboard.overview.categoryGroups.detailList.tip') }}
            </span>
          </div>

          <CategoryDetailList
              :categories="store.data.categories"
              :selected-category-ids="selectedCategoryIds"
              :context="context"
              @toggle="toggleCategory"
          />
        </div>
      </div>
    </template>

    <div v-else-if="store.loading" class="py-16 text-center text-sm text-zinc-400 dark:text-zinc-500">
      {{ t('common.app.loading') }}
    </div>

    <div v-else-if="store.error" class="py-16 text-center text-sm text-rose-500 dark:text-rose-400">
      {{ store.error }}
    </div>
  </div>
</template>