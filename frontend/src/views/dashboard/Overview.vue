<script setup lang="ts">
import BalanceCard from "@views/dashboard/components/BalanceCard.vue";
import QuickAddCard from "@views/dashboard/components/QuickAddCard.vue";
import CategoryBreakdown from "@views/dashboard/components/CategoryBreakdown.vue";
import SharedBudgetCard from "@views/dashboard/components/SharedBudgetCard.vue";
import UpcomingBills from "@views/dashboard/components/UpcomingBills.vue";
import RecentTransactions from "@views/dashboard/components/RecentTransactions.vue";
</script>

<template>
  <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
    <BalanceCard />
    <QuickAddCard />
    <CategoryBreakdown />
    <SharedBudgetCard />
    <UpcomingBills />
    <RecentTransactions />
  </div>
</template>

<style scoped></style>