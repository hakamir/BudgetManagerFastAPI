<script setup lang="ts">
import {computed, ref} from "vue";
import {useI18n} from "vue-i18n";
import {ArrowDown, ArrowUp, ReceiptText, TrendingUp} from "@lucide/vue";
import type {DashboardCategoryBreakdown} from "@api/analytics.ts";
import {formatMoney, formatPercentage, trendClass} from "@utils/format.ts";
import {List, PieChart} from "@lucide/vue";
import CategoryDonutChart from "@views/dashboard/overview/category-group/components/CategoryDonutChart.vue";


const props = defineProps<{
  expenses: DashboardCategoryBreakdown;
  income: DashboardCategoryBreakdown;
}>();

const emit = defineEmits<{
  (e: "select-category-group", categoryGroupPublicId: string): void;
}>();

const {t} = useI18n();

type Tab = "expenses" | "income";
type ViewMode = "list" | "pie";

const activeTab = ref<Tab>("expenses");
const viewMode = ref<ViewMode>("list");
const showAll = ref(false);

const source = computed(() => activeTab.value === "expenses" ? props.expenses : props.income);

const sortedItems = computed(() => [...source.value.items].sort((a, b) => b.total - a.total));

const visibleItems = computed(() => showAll.value ? sortedItems.value : sortedItems.value.slice(0, 5));

const remainingCount = computed(() => Math.max(0, sortedItems.value.length - 5));

const context = computed(() => activeTab.value === "expenses" ? "negative_is_good" : "positive_is_good");

const barColor = computed(() =>
    activeTab.value === "expenses"
        ? "bg-royalblue-500 dark:bg-royalblue-400"
        : "bg-emerald-500 dark:bg-emerald-400"
);

const centerCaption = computed(() => activeTab.value === "expenses" ? t("common.financial.expense", 2) : t("common.financial.income", 2));

const toggleShowAll = () => showAll.value = !showAll.value;

const selectTab = (tab: Tab) => {
  activeTab.value = tab;
  showAll.value = false;
};
</script>

<template>
  <div class="lg:col-span-1 rounded-2xl border border-zinc-200 dark:border-white/10
               bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-5"
  >
    <div class="flex items-center justify-between gap-3">
      <div class="flex items-center gap-3">
        <div
            class="flex size-9 items-center justify-center rounded-xl  bg-royalblue-500/10 text-royalblue-600
                   dark:bg-royalblue-500/15 dark:text-royalblue-400"
        >
          <ReceiptText v-if="activeTab === 'expenses'" :size="18"/>
          <TrendingUp v-else :size="18"/>
        </div>

        <div class="flex flex-col">
          <span class="text-sm text-zinc-700 dark:text-zinc-200">
            {{ activeTab === "expenses" ? t("common.financial.spending") : t("common.financial.income", 2) }}
          </span>
          <span class="text-xs text-zinc-400 dark:text-zinc-500">
            {{ t("dashboard.overview.categoryBreakdown.subtitle") }}
          </span>
        </div>
      </div>

      <span class="font-mono text-sm tabular-nums text-zinc-900 dark:text-white">
        {{ formatMoney(source.total) }}
      </span>
    </div>

    <div class="flex items-center gap-2">
      <div class="flex flex-1 gap-1 rounded-lg bg-zinc-100 dark:bg-white/5 p-1 text-xs font-medium">
        <button
            class="flex-1 rounded-md py-1.5 transition-colors"
            :class="activeTab === 'expenses'
                  ? 'bg-white dark:bg-zinc-800 text-zinc-900 dark:text-white shadow-sm'
                  : 'text-zinc-500 dark:text-zinc-400 hover:text-zinc-700 dark:hover:text-zinc-200'"
            @click="selectTab('expenses')"
        >
          {{ t("common.financial.expense", 2) }}
        </button>

        <button
            class="flex-1 rounded-md py-1.5 transition-colors"
            :class="activeTab === 'income'
                  ? 'bg-white dark:bg-zinc-800 text-zinc-900 dark:text-white shadow-sm'
                  : 'text-zinc-500 dark:text-zinc-400 hover:text-zinc-700 dark:hover:text-zinc-200'"
            @click="selectTab('income')"
        >
          {{ t("common.financial.income", 2) }}
        </button>
      </div>

      <div class="flex gap-1 rounded-lg bg-zinc-100 dark:bg-white/5 p-1">
        <button
            type="button"
            title="Liste"
            class="flex items-center justify-center w-7 h-7 rounded-md transition-colors"
            :class="viewMode === 'list'
                  ? 'bg-white dark:bg-zinc-800 text-zinc-900 dark:text-white shadow-sm'
                  : 'text-zinc-400 dark:text-zinc-500 hover:text-zinc-700 dark:hover:text-zinc-200'"
            @click="viewMode = 'list'"
        >
          <List :size="14"/>
        </button>

        <button
            type="button"
            title="Camembert"
            class="flex items-center justify-center w-7 h-7 rounded-md transition-colors"
            :class="viewMode === 'pie'
                  ? 'bg-white dark:bg-zinc-800 text-zinc-900 dark:text-white shadow-sm'
                  : 'text-zinc-400 dark:text-zinc-500 hover:text-zinc-700 dark:hover:text-zinc-200'"
            @click="viewMode = 'pie'"
        >
          <PieChart :size="14"/>
        </button>
      </div>
    </div>

    <!-- Vue liste -->
    <template v-if="viewMode === 'list'">
      <div v-if="visibleItems.length" class="flex flex-col gap-4">
        <div v-for="item in visibleItems"
             :key="item.category_group.public_id"
             class="flex flex-col gap-2 text-left rounded-lg -mx-1 px-1 py-0.5
                         hover:bg-zinc-50 dark:hover:bg-white/5 transition-colors cursor-pointer"
             @click="emit('select-category-group', item.category_group.public_id)"
        >
          <div class="flex items-center justify-between gap-3">
            <span class="min-w-0 truncate text-sm text-zinc-700 dark:text-zinc-300">
                {{ item.category_group.name }}
            </span>

            <div class="flex shrink-0 items-center gap-2">
              <span class="font-mono text-xs tabular-nums text-zinc-900 dark:text-white">
                  {{ formatMoney(item.total) }}
              </span>

              <span class="font-mono text-[11px] tabular-nums text-zinc-400 dark:text-zinc-500">
                {{ item.percentage.toFixed(1) }} %
              </span>
            </div>
          </div>

          <div class="h-1.5 w-full overflow-hidden rounded-full bg-zinc-100 dark:bg-white/5">
            <div class="h-full rounded-full transition-all duration-500"
                 :class="barColor"
                 :style="{width: `${Math.min(100, item.percentage)}%`}"
            />
          </div>

          <div v-if="item.comparison && item.comparison.percentage_change !== null"
               class="flex items-center gap-1.5 text-[11px] font-mono tabular-nums"
               :class="trendClass(item.comparison.percentage_change, context)"
          >
            {{ formatPercentage(item.comparison.percentage_change) }}
            <span class="text-zinc-400 dark:text-zinc-500 font-sans">
              {{ t("dashboard.overview.categoryBreakdown.previousPeriodCompare") }}
            </span>
          </div>
        </div>
      </div>

      <div v-else class="flex flex-1 items-center justify-center py-8">
              <span class="text-sm text-zinc-400 dark:text-zinc-500">
                  {{ t("dashboard.overview.categoryBreakdown.noTransaction") }}
              </span>
      </div>

      <button v-if="remainingCount > 0"
              type="button"
              class="flex items-center justify-center gap-1.5
                     text-xs text-zinc-400 dark:text-zinc-500
                     hover:text-zinc-700 dark:hover:text-zinc-200
                     transition-colors"
              @click="toggleShowAll"
      >
        <span v-if="!showAll">Show {{ remainingCount }} more</span>
        <span v-else>Show less</span>
        <ArrowDown v-if="!showAll" :size="13"/>
        <ArrowUp v-else :size="13"/>
      </button>
    </template>

    <!-- Vue camembert -->
    <CategoryDonutChart
        v-else
        :key="activeTab"
        :items="sortedItems"
        :total="Number(source.total)"
        :center-caption="centerCaption"
        @select-category-group="emit('select-category-group', $event)"
    />
  </div>
</template>