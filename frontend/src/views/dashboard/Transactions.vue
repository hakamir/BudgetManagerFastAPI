<script setup lang="ts">
import { ref, computed } from 'vue'

const filter = ref('all')

const transactions = [
  { label: 'Salary', category: 'Income', date: 'Jan 3', amount: 2400, color: 'bg-emerald-400' },
  { label: 'Carrefour', category: 'Groceries', date: 'Jan 4', amount: -64.3, color: 'bg-royalblue-500' },
  { label: 'Netflix', category: 'Subscriptions', date: 'Jan 14', amount: -15, color: 'bg-mediumpurple-400' },
  { label: 'Rent share', category: 'Shared', date: 'Jan 1', amount: -600, color: 'bg-rose-400' },
  { label: 'SNCF', category: 'Transport', date: 'Jan 6', amount: -42.5, color: 'bg-dodgerblue-400' },
  { label: 'Freelance', category: 'Income', date: 'Jan 10', amount: 350, color: 'bg-emerald-400' },
  { label: 'Electricity', category: 'Shared', date: 'Jan 20', amount: -45, color: 'bg-rose-400' },
]

const categories = ['all', 'Income', 'Groceries', 'Subscriptions', 'Shared', 'Transport']

const filtered = computed(() =>
  filter.value === 'all' ? transactions : transactions.filter(t => t.category === filter.value)
)
</script>

<template>
  <div class="flex flex-col gap-6">
    <div class="flex items-center justify-between flex-wrap gap-4">
      <h1 class="font-display text-2xl font-semibold text-zinc-900 dark:text-white">Transactions</h1>
      <div class="flex items-center gap-2 flex-wrap">
        <button
          v-for="cat in categories"
          :key="cat"
          @click="filter = cat"
          class="text-xs font-medium px-3 py-1.5 rounded-full transition-colors duration-150"
          :class="filter === cat
            ? 'bg-royalblue-500 text-white'
            : 'bg-zinc-100 dark:bg-white/5 text-zinc-600 dark:text-zinc-400 hover:bg-zinc-200 dark:hover:bg-white/10'"
        >
          {{ cat === 'all' ? 'All' : cat }}
        </button>
      </div>
    </div>

    <div class="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-1">
      <div
        v-for="tx in filtered"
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

      <p v-if="filtered.length === 0" class="text-sm text-zinc-500 dark:text-zinc-400 text-center py-8">
        No transactions in this category yet.
      </p>
    </div>
  </div>
</template>

<style scoped></style>