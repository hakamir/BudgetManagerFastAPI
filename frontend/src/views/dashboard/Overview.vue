<script setup lang="ts">
import {computed, onMounted} from "vue";
import {useRouter} from "vue-router";
import {useAnalyticsStore} from "@stores/analytics.ts";

import BalanceCard from "@views/dashboard/components/overview/BalanceCard.vue";
import QuickAddCard from "@views/dashboard/components/overview/QuickAddCard.vue";
import CategoryBreakdown from "@views/dashboard/components/overview/CategoryBreakdown.vue";
import HighlightsCard from "@views/dashboard/components/overview/HighlightsCard.vue";

const router = useRouter();
const analyticsStore = useAnalyticsStore();

const analytics = computed(() => analyticsStore.dashboardAnalytics);

onMounted(() => {
    analyticsStore.fetchDashboardAnalytics();
});

const goToCategoryGroup = (categoryGroupPublicId: string) => {
    router.push({
        name: "category-group-detail",
        params: {id: categoryGroupPublicId},
        query: {
            booked_from: analyticsStore.bookedFrom,
            booked_to: analyticsStore.bookedTo,
        },
    });
};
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
                @select-category-group="goToCategoryGroup"
            />

            <HighlightsCard
                :highlights="analytics.highlights"
                @select-category-group="goToCategoryGroup"
            />
        </template>
    </div>
</template>

<style scoped></style>