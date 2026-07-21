<script setup lang="ts">
const balance = 2384.12
const trend = [40, 55, 45, 70, 60, 80, 65] // hauteurs relatives, mock 7 derniers jours
</script>

<template>
  <div class="lg:col-span-2 rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-6">
    <div class="flex items-center justify-between">
      <span class="text-sm text-zinc-500 dark:text-zinc-400">Total balance</span>
      <span class="text-xs font-mono text-emerald-500 dark:text-emerald-400">+4.2% this month</span>
    </div>

    <span class="font-mono text-4xl font-medium tabular-nums text-zinc-900 dark:text-white">
      {{ balance.toLocaleString('en-US', { style: 'currency', currency: 'EUR' }) }}
    </span>

    <div class="flex items-end gap-1.5 h-16">
      <div
        v-for="(h, i) in trend"
        :key="i"
        class="flex-1 rounded-t-sm bg-royalblue-500/70 dark:bg-royalblue-500/60"
        :style="{ height: h + '%' }"
      />
    </div>
  </div>
</template>

<style scoped></style>