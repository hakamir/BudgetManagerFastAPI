<script setup lang="ts">
const bills = [
  { label: 'Rent', date: 'Jan 1', amount: 1200 },
  { label: 'Netflix', date: 'Jan 14', amount: 15 },
  { label: 'Electricity', date: 'Jan 20', amount: 90 },
]
</script>

<template>
  <div class="lg:col-span-1 rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-3">
    <span class="text-sm text-zinc-500 dark:text-zinc-400">Upcoming renewals</span>

    <div v-for="bill in bills" :key="bill.label" class="flex items-center justify-between text-sm py-1.5">
      <div class="flex items-center gap-3">
        <span class="font-mono text-xs text-zinc-400 dark:text-zinc-500 w-10">{{ bill.date }}</span>
        <span class="text-zinc-700 dark:text-zinc-300">{{ bill.label }}</span>
      </div>
      <span class="font-mono tabular-nums text-zinc-900 dark:text-white">
        {{ bill.amount.toLocaleString('en-US', { style: 'currency', currency: 'EUR' }) }}
      </span>
    </div>
  </div>
</template>

<style scoped></style>