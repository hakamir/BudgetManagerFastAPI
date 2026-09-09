<script setup lang="ts">
import {computed, onMounted} from "vue";
import {useAnalyticsStore} from "@stores/analytics.ts";

import BalanceCard from "@views/dashboard/components/overview/BalanceCard.vue";
import QuickAddCard from "@views/dashboard/components/overview/QuickAddCard.vue";
import CategoryBreakdown from "@views/dashboard/components/overview/CategoryBreakdown.vue";
import HighlightsCard from "@views/dashboard/components/overview/HighlightsCard.vue";

const analyticsStore = useAnalyticsStore();

const analytics = computed(() => analyticsStore.dashboardAnalytics);

onMounted(() => {
    analyticsStore.fetchDashboardAnalytics();
});
</script>

<template>
    <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <template v-if="analytics">
            <BalanceCard
                :overview="analytics.overview"
                :period="analytics.period"
            />

            <QuickAddCard />

            <CategoryBreakdown
                :expenses="analytics.expenses"
                :income="analytics.income"
            />

            <HighlightsCard
                :highlights="analytics.highlights"
            />
        </template>
    </div>
</template>

<style scoped></style>