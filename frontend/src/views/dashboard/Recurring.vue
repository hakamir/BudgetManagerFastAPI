<script setup lang="ts">
const recurring = [
  { label: 'Rent', frequency: 'Monthly', nextDate: 'Feb 1', amount: 1200, shared: true },
  { label: 'Netflix', frequency: 'Monthly', nextDate: 'Jan 14', amount: 15, shared: true },
  { label: 'Gym membership', frequency: 'Monthly', nextDate: 'Jan 28', amount: 35, shared: false },
  { label: 'Car insurance', frequency: 'Yearly', nextDate: 'Mar 15', amount: 480, shared: false },
]
</script>

<template>
  <div class="flex flex-col gap-6">
    <div class="flex items-center justify-between">
      <h1 class="font-display text-2xl font-semibold text-zinc-900 dark:text-white">Recurring costs</h1>
      <button class="text-sm font-medium text-white bg-royalblue-500 hover:bg-royalblue-600 px-4 py-2 rounded-full transition-colors duration-200">
        + Add subscription
      </button>
    </div>

    <div class="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-1">
      <div
        v-for="item in recurring"
        :key="item.label"
        class="flex items-center justify-between py-4 border-b border-zinc-100 dark:border-white/5 last:border-0"
      >
        <div class="flex flex-col gap-1">
          <div class="flex items-center gap-2">
            <span class="text-sm text-zinc-900 dark:text-white">{{ item.label }}</span>
            <span v-if="item.shared" class="text-xs font-mono px-2 py-0.5 rounded-full bg-rose-400/10 text-rose-500 dark:text-rose-400">
              shared
            </span>
          </div>
          <span class="text-xs text-zinc-500 dark:text-zinc-500">{{ item.frequency }} · next on {{ item.nextDate }}</span>
        </div>
        <span class="font-mono text-sm tabular-nums text-zinc-900 dark:text-white">
          {{ item.amount.toLocaleString('en-US', { style: 'currency', currency: 'EUR' }) }}
        </span>
      </div>
    </div>
  </div>
</template>

<style scoped></style>