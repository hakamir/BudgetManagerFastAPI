<script setup lang="ts">
const categories = [
  { label: 'Groceries', spent: 320, budget: 400, color: 'bg-royalblue-500' },
  { label: 'Subscriptions', spent: 65, budget: 60, color: 'bg-mediumpurple-400' },
  { label: 'Transport', spent: 90, budget: 150, color: 'bg-dodgerblue-400' },
  { label: 'Shared', spent: 645, budget: 700, color: 'bg-rose-400' },
  { label: 'Leisure', spent: 40, budget: 120, color: 'bg-emerald-400' },
]

function percent(spent: number, budget: number) {
  return Math.min((spent / budget) * 100, 100)
}
</script>

<template>
  <div class="flex flex-col gap-6">
    <div class="flex items-center justify-between">
      <h1 class="font-display text-2xl font-semibold text-zinc-900 dark:text-white">Categories</h1>
      <button class="text-sm font-medium text-white bg-royalblue-500 hover:bg-royalblue-600 px-4 py-2 rounded-full transition-colors duration-200">
        + New category
      </button>
    </div>

    <div class="grid sm:grid-cols-2 lg:grid-cols-3 gap-5">
      <div
        v-for="cat in categories"
        :key="cat.label"
        class="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-5 flex flex-col gap-4"
      >
        <div class="flex items-center justify-between">
          <span class="font-medium text-zinc-900 dark:text-white">{{ cat.label }}</span>
          <span
            v-if="cat.spent > cat.budget"
            class="text-xs font-mono text-rose-500 dark:text-rose-400"
          >
            over budget
          </span>
        </div>

        <div class="h-2 w-full rounded-full bg-zinc-100 dark:bg-white/5 overflow-hidden">
          <div
            class="h-full rounded-full"
            :class="cat.spent > cat.budget ? 'bg-rose-400' : cat.color"
            :style="{ width: percent(cat.spent, cat.budget) + '%' }"
          />
        </div>

        <div class="flex items-center justify-between text-sm font-mono tabular-nums">
          <span class="text-zinc-900 dark:text-white">{{ cat.spent.toLocaleString('en-US', { style: 'currency', currency: 'EUR' }) }}</span>
          <span class="text-zinc-400 dark:text-zinc-500">/ {{ cat.budget.toLocaleString('en-US', { style: 'currency', currency: 'EUR' }) }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped></style>