<script setup lang="ts">
import {
    ArrowDownRight,
    ArrowUpRight,
    Lightbulb,
    TrendingUp,
} from "@lucide/vue";
import type {AnalyticsHighlight} from "@api/analytics.ts";
import {formatMoney, formatPercentage} from "@utils/format.ts";

defineProps<{
    highlights: AnalyticsHighlight[];
}>();

const emit = defineEmits<{
    (e: "select-category-group", categoryGroupPublicId: string): void;
}>();

const getTitle = (type: AnalyticsHighlight["type"]) => {
    switch (type) {
        case "largest_category":
            return "Largest expense";
        case "largest_increase":
            return "Largest increase";
        case "largest_decrease":
            return "Largest decrease";
    }
};

const getName = (highlight: AnalyticsHighlight) =>
    highlight.category?.name ?? highlight.category_group?.name ?? "Unknown";
</script>

<template>
    <div
        class="lg:col-span-2 rounded-2xl border border-zinc-200 dark:border-white/10
               bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl
               p-6 flex flex-col gap-5"
    >
        <div class="flex items-center gap-3">
            <div
                class="flex size-9 items-center justify-center rounded-xl
                       bg-amber-500/10 text-amber-600
                       dark:bg-amber-400/10 dark:text-amber-400"
            >
                <Lightbulb :size="18"/>
            </div>

            <div class="flex flex-col">
                <span class="text-sm text-zinc-700 dark:text-zinc-200">Highlights</span>
                <span class="text-xs text-zinc-400 dark:text-zinc-500">Things worth noticing</span>
            </div>
        </div>

        <div v-if="highlights.length" class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <component
                :is="highlight.category_group ? 'button' : 'div'"
                v-for="(highlight, index) in highlights"
                :key="`${highlight.type}-${highlight.category_group?.public_id ?? 'unknown'}-${index}`"
                type="button"
                class="text-left rounded-xl border border-zinc-200/80 dark:border-white/10
                       bg-zinc-50/70 dark:bg-white/2.5 p-4 transition-colors"
                :class="highlight.category_group ? 'hover:bg-zinc-100/70 dark:hover:bg-white/5 cursor-pointer' : ''"
                @click="highlight.category_group && emit('select-category-group', highlight.category_group.public_id)"
            >
                <div class="flex items-start justify-between gap-3">
                    <div class="flex items-center gap-2">
                        <ArrowUpRight
                            v-if="highlight.type === 'largest_increase'"
                            :size="15"
                            class="text-rose-500 dark:text-rose-400"
                        />
                        <ArrowDownRight
                            v-else-if="highlight.type === 'largest_decrease'"
                            :size="15"
                            class="text-emerald-500 dark:text-emerald-400"
                        />
                        <TrendingUp
                            v-else
                            :size="15"
                            class="text-royalblue-500 dark:text-royalblue-400"
                        />
                        <span class="text-xs font-medium text-zinc-500 dark:text-zinc-400">
                            {{ getTitle(highlight.type) }}
                        </span>
                    </div>

                    <span class="font-mono text-sm font-medium tabular-nums text-zinc-900 dark:text-white">
                        {{ highlight.amount !== null ? formatMoney(highlight.amount) : "—" }}
                    </span>
                </div>

                <div class="mt-3 flex flex-col gap-1">
                    <span class="text-sm text-zinc-800 dark:text-zinc-200">
                        {{ getName(highlight) }}
                    </span>

                    <div
                        v-if="highlight.comparison"
                        class="flex items-center gap-1.5 text-xs font-mono tabular-nums"
                        :class="
                            highlight.type === 'largest_decrease'
                                ? 'text-emerald-500 dark:text-emerald-400'
                                : 'text-rose-500 dark:text-rose-400'
                        "
                    >
                        {{ formatPercentage(highlight.comparison.percentage_change) }}
                        <span class="text-zinc-400 dark:text-zinc-500 font-sans">vs previous period</span>
                    </div>
                </div>
            </component>
        </div>

        <div v-else class="py-8 text-center text-sm text-zinc-400 dark:text-zinc-500">
            Nothing notable for this period.
        </div>
    </div>
</template>