<script setup lang="ts">
import {computed, onMounted, ref} from "vue";
import {useRouter} from "vue-router";
import {useI18n} from "vue-i18n";
import {useAnalyticsStore} from "@stores/analytics.ts";

import BalanceCard from "@views/dashboard/overview/components/BalanceCard.vue";
import QuickAddCard from "@views/dashboard/overview/components/QuickAddCard.vue";
import CategoryBreakdown from "@views/dashboard/overview/components/CategoryBreakdown.vue";
import HighlightsCard from "@views/dashboard/overview/components/HighlightsCard.vue";
import PeriodSelector from "@components/calendar/PeriodSelector.vue";
import TransactionCreateModal from "@views/dashboard/accounts/components/TransactionCreateModal.vue";
import type {TransactionCreate} from "@api/transaction.ts";
import type {CategoryGroupsWithCategoriesByTransactionType} from "@api/category.ts";
import {useCategoryStore} from "@stores/category.ts";
import {useTransactionStore} from "@stores/transaction.ts";

const router = useRouter();
const analyticsStore = useAnalyticsStore();

const showTransactionCreateModal = ref(false);
const categories = ref<CategoryGroupsWithCategoriesByTransactionType>();
const categoryStore = useCategoryStore();
const transactionStore = useTransactionStore();

const analytics = computed(() => analyticsStore.dashboardAnalytics);

const {locale} = useI18n();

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

const handlePeriodChange = ({bookedFrom, bookedTo}: {
  bookedFrom: string;
  bookedTo: string;
}) => {
  analyticsStore.bookedFrom = bookedFrom;
  analyticsStore.bookedTo = bookedTo;
  analyticsStore.fetchDashboardAnalytics();
};

onMounted(async () => {
  if (!categoryStore.categoryTree) {
    await categoryStore.fetchCategoryTree();
  }
  categories.value = categoryStore.getAllCategories() as CategoryGroupsWithCategoriesByTransactionType;
})

const openTransactionCreateModal = () => {
  showTransactionCreateModal.value = true;
}

const createTransactions = (transactions: TransactionCreate[]) => {
  transactionStore.createUserTransaction(transactions);
}
</script>

<template>
  <div class="custom-scrollbar">
    <div class="flex mb-8">
      <PeriodSelector
          :bookedFrom="analyticsStore.bookedFrom"
          :bookedTo="analyticsStore.bookedTo"
          :locale="locale"
          @change="handlePeriodChange"
          width="16rem"
      />
    </div>
    <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
      <template v-if="analytics">
        <BalanceCard
            :overview="analytics.overview"
            :period="analytics.period"
        />

        <QuickAddCard @click="openTransactionCreateModal"/>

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
    <TransactionCreateModal v-if="categories" v-model="showTransactionCreateModal" :categories="categories"
                            @submit="createTransactions"/>
  </div>
</template>

<style scoped></style>