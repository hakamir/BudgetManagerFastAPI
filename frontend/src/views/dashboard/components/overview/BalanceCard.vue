<script setup lang="ts">
import {computed} from "vue";
import {ArrowDownRight, ArrowUpRight, Wallet} from "@lucide/vue";
import type {AnalyticsPeriod, DashboardOverview} from "@api/analytics.ts";
import {formatMoney, formatPercentage} from "../../../../utils/format";

const props = defineProps<{
    overview: DashboardOverview;
    period: AnalyticsPeriod;
}>();

const balanceClass = computed(() => {
    if (props.overview.balance > 0) return "text-emerald-500 dark:text-emerald-400";
    if (props.overview.balance < 0) return "text-rose-500 dark:text-rose-400";
    return "text-zinc-900 dark:text-white";
});

const balanceLabel = computed(() => {
    if (props.overview.balance > 0) return "Positive balance";
    if (props.overview.balance < 0) return "Negative balance";
    return "Balanced";
});

const formatPeriod = (date: string) =>
    new Date(`${date}T00:00:00`).toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
        year: "numeric",
    });

// Petite ligne "Avg X • Median Y" sous chaque bloc, uniquement si
// les données existent (median_transaction peut être null).
const formatStatLine = (summary: DashboardOverview["income"]) => {
    const parts = [`Avg ${formatMoney(summary.average_transaction)}`];

    if (summary.median_transaction !== null) {
        parts.push(`Median ${formatMoney(summary.median_transaction)}`);
    }

    return parts.join(" • ");
};
</script>

<template>
    <div
        class="lg:col-span-2 rounded-2xl border border-zinc-200 dark:border-white/10
               bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl
               p-6 flex flex-col gap-6"
    >
        <div class="flex items-center justify-between gap-4">
            <div class="flex items-center gap-3">
                <div
                    class="flex size-9 items-center justify-center rounded-xl
                           bg-royalblue-500/10 text-royalblue-600
                           dark:bg-royalblue-500/15 dark:text-royalblue-400"
                >
                    <Wallet :size="18"/>
                </div>

                <div class="flex flex-col">
                    <span class="text-sm text-zinc-500 dark:text-zinc-400">
                        Financial overview
                    </span>

                    <span class="text-xs text-zinc-400 dark:text-zinc-500">
                        {{ formatPeriod(period.start) }} – {{ formatPeriod(period.end) }}
                    </span>
                </div>
            </div>

            <span
                class="hidden sm:block text-xs font-medium px-2.5 py-1 rounded-full"
                :class="
                    overview.balance > 0
                        ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
                        : overview.balance < 0
                            ? 'bg-rose-500/10 text-rose-600 dark:text-rose-400'
                            : 'bg-zinc-500/10 text-zinc-500 dark:text-zinc-400'
                "
            >
                {{ balanceLabel }}
            </span>
        </div>

        <div class="flex flex-col gap-1">
            <span class="text-xs uppercase tracking-wide text-zinc-400 dark:text-zinc-500">
                Balance
            </span>

            <span
                class="font-mono text-4xl sm:text-5xl font-medium tabular-nums tracking-tight"
                :class="balanceClass"
            >
                {{ formatMoney(overview.balance) }}
            </span>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <!-- Income -->
            <div
                class="rounded-xl border border-zinc-200/80 dark:border-white/10
                       bg-zinc-50/70 dark:bg-white/2.5 p-4"
            >
                <div class="flex items-center justify-between mb-3">
                    <span class="text-xs text-zinc-500 dark:text-zinc-400">Income</span>
                    <ArrowUpRight :size="16" class="text-emerald-500 dark:text-emerald-400"/>
                </div>

                <div class="flex items-end justify-between gap-3">
                    <span class="font-mono text-lg font-medium tabular-nums text-zinc-900 dark:text-white">
                        {{ formatMoney(overview.income.total) }}
                    </span>

                    <span
                        class="text-xs font-mono tabular-nums"
                        :class="
                            overview.income.comparison.percentage_change === null
                                ? 'text-zinc-400 dark:text-zinc-500'
                                : overview.income.comparison.percentage_change >= 0
                                    ? 'text-emerald-500 dark:text-emerald-400'
                                    : 'text-rose-500 dark:text-rose-400'
                        "
                    >
                        {{ formatPercentage(overview.income.comparison.percentage_change) }}
                    </span>
                </div>

                <span class="mt-1 block text-xs text-zinc-400 dark:text-zinc-500">
                    {{ overview.income.transaction_count }}
                    transaction{{ overview.income.transaction_count > 1 ? "s" : "" }}
                    <template v-if="overview.income.transaction_count > 0">
                        · {{ formatStatLine(overview.income) }}
                    </template>
                </span>
            </div>

            <!-- Expenses -->
            <div
                class="rounded-xl border border-zinc-200/80 dark:border-white/10
                       bg-zinc-50/70 dark:bg-white/2.5 p-4"
            >
                <div class="flex items-center justify-between mb-3">
                    <span class="text-xs text-zinc-500 dark:text-zinc-400">Expenses</span>
                    <ArrowDownRight :size="16" class="text-rose-500 dark:text-rose-400"/>
                </div>

                <div class="flex items-end justify-between gap-3">
                    <span class="font-mono text-lg font-medium tabular-nums text-zinc-900 dark:text-white">
                        {{ formatMoney(overview.expenses.total) }}
                    </span>

                    <span
                        class="text-xs font-mono tabular-nums"
                        :class="
                            overview.expenses.comparison.percentage_change === null
                                ? 'text-zinc-400 dark:text-zinc-500'
                                : overview.expenses.comparison.percentage_change <= 0
                                    ? 'text-emerald-500 dark:text-emerald-400'
                                    : 'text-rose-500 dark:text-rose-400'
                        "
                    >
                        {{ formatPercentage(overview.expenses.comparison.percentage_change) }}
                    </span>
                </div>

                <span class="mt-1 block text-xs text-zinc-400 dark:text-zinc-500">
                    {{ overview.expenses.transaction_count }}
                    transaction{{ overview.expenses.transaction_count > 1 ? "s" : "" }}
                    <template v-if="overview.expenses.transaction_count > 0">
                        · {{ formatStatLine(overview.expenses) }}
                    </template>
                </span>
            </div>
        </div>
    </div>
</template>

<style scoped></style>