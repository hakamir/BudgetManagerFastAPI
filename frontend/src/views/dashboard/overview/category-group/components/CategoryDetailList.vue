<script setup lang="ts">
import {computed} from "vue";
import type {CategoryDetail} from "@api/analytics.ts";
import {colorForIndex} from "@utils/charts/palette.ts";
import {formatMoney, formatPercentage, trendClass} from "@utils/format.ts";

const props = defineProps<{
  categories: CategoryDetail[];
  selectedCategoryIds: Set<string>;
  // "expenses" -> une hausse est négative (rouge). "income" -> une hausse est positive (vert).
  context: "expenses" | "income";
}>();

const emit = defineEmits<{
  (e: "toggle", categoryPublicId: string): void;
}>();

const sorted = computed(() =>
    [...props.categories].map((cat, i) => ({cat, index: i})).sort((a, b) => b.cat.total - a.cat.total)
);

const trendContext = computed(() =>
    props.context === "expenses" ? "negative_is_good" : "positive_is_good"
);
</script>

<template>
  <div class="flex flex-col gap-2">
    <div
        v-for="{cat, index} in sorted"
        :key="cat.category.public_id"
        class="w-full text-left rounded-xl border p-3 transition-colors duration-150 cursor-pointer"
        :class="
                selectedCategoryIds.has(cat.category.public_id)
                    ? 'border-royalblue-300 dark:border-royalblue-500/50 bg-royalblue-50/50 dark:bg-royalblue-500/5'
                    : 'border-zinc-200/80 dark:border-white/10 bg-zinc-50/70 dark:bg-white/2.5 hover:bg-zinc-100/70 dark:hover:bg-white/5'
            "
        @click="emit('toggle', cat.category.public_id)"
    >
      <div class="flex items-center justify-between gap-3">
        <div class="flex min-w-0 items-center gap-2">
                    <span
                        class="size-2.5 shrink-0 rounded-full"
                        :style="{ backgroundColor: colorForIndex(index) }"
                    />
          <span class="min-w-0 truncate text-sm text-zinc-700 dark:text-zinc-300">
                        {{ cat.category.name }}
                    </span>
        </div>

        <div class="flex shrink-0 items-center gap-2">
                    <span class="font-mono text-xs tabular-nums text-zinc-900 dark:text-white">
                        {{ formatMoney(cat.total) }}
                    </span>
          <span class="font-mono text-[11px] tabular-nums text-zinc-400 dark:text-zinc-500">
                        {{ cat.percentage.toFixed(1) }} %
                    </span>
        </div>
      </div>

      <div class="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-zinc-100 dark:bg-white/5">
        <div
            class="h-full rounded-full transition-all duration-500"
            :style="{ width: `${Math.min(100, cat.percentage)}%`, backgroundColor: colorForIndex(index) }"
        />
      </div>

      <div
          class="mt-2 flex items-center justify-between text-[11px] font-mono tabular-nums text-zinc-400 dark:text-zinc-500">
                <span>
                    {{ cat.transaction_count }} tx · avg {{ formatMoney(cat.average_transaction) }}
                </span>

        <span
            v-if="cat.comparison && cat.comparison.percentage_change !== null"
            :class="trendClass(cat.comparison.percentage_change, trendContext)"
        >
                    {{ formatPercentage(cat.comparison.percentage_change) }} vs previous
                </span>
      </div>
    </div>
  </div>
</template>