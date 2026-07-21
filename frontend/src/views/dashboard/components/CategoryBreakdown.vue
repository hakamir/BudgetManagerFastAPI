<script setup lang="ts">
const categories = [
  { label: 'Groceries', amount: 320, percent: 38, color: 'bg-royalblue-500' },
  { label: 'Rent share', amount: 300, percent: 30, color: 'bg-mediumpurple-400' },
  { label: 'Subscriptions', amount: 65, percent: 12, color: 'bg-emerald-400' },
  { label: 'Transport', amount: 90, percent: 20, color: 'bg-dodgerblue-400' },
]
</script>

<template>
  <div class="lg:col-span-1 rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-4">
    <span class="text-sm text-zinc-500 dark:text-zinc-400">Spending by category</span>

    <div v-for="cat in categories" :key="cat.label" class="flex flex-col gap-1.5">
      <div class="flex items-center justify-between text-sm">
        <span class="text-zinc-700 dark:text-zinc-300">{{ cat.label }}</span>
        <span class="font-mono tabular-nums text-zinc-900 dark:text-white">
          {{ cat.amount.toLocaleString('en-US', { style: 'currency', currency: 'EUR' }) }}
        </span>
      </div>
      <div class="h-1.5 w-full rounded-full bg-zinc-100 dark:bg-white/5 overflow-hidden">
        <div class="h-full rounded-full" :class="cat.color" :style="{ width: cat.percent + '%' }" />
      </div>
    </div>
  </div>
</template>

<style scoped></style>