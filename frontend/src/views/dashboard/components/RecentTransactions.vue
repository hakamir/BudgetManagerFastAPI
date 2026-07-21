<script setup lang="ts">
const transactions = [
  { label: 'Salary', category: 'Income', date: 'Jan 3', amount: 2400, color: 'bg-emerald-400' },
  { label: 'Carrefour', category: 'Groceries', date: 'Jan 4', amount: -64.3, color: 'bg-royalblue-500' },
  { label: 'Netflix', category: 'Subscriptions', date: 'Jan 14', amount: -15, color: 'bg-mediumpurple-400' },
  { label: 'Rent share', category: 'Shared', date: 'Jan 1', amount: -600, color: 'bg-rose-400' },
]
</script>

<template>
  <div class="lg:col-span-3 rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-1">
    <span class="text-sm text-zinc-500 dark:text-zinc-400 mb-3">Recent transactions</span>

    <div
      v-for="tx in transactions"
      :key="tx.label + tx.date"
      class="flex items-center justify-between py-3 border-b border-zinc-100 dark:border-white/5 last:border-0"
    >
      <div class="flex items-center gap-3">
        <span class="w-2 h-2 rounded-full" :class="tx.color" />
        <div class="flex flex-col">
          <span class="text-sm text-zinc-900 dark:text-white">{{ tx.label }}</span>
          <span class="text-xs text-zinc-500 dark:text-zinc-500">{{ tx.category }} · {{ tx.date }}</span>
        </div>
      </div>
      <span
        class="font-mono text-sm tabular-nums"
        :class="tx.amount > 0 ? 'text-emerald-500 dark:text-emerald-400' : 'text-zinc-900 dark:text-white'"
      >
        {{ tx.amount > 0 ? '+' : '' }}{{ tx.amount.toLocaleString('en-US', { style: 'currency', currency: 'EUR' }) }}
      </span>
    </div>
  </div>
</template>

<style scoped></style>