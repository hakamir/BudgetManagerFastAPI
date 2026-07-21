<script setup lang="ts">
const renewals = [
  { label: 'Rent', date: 'Jan 1', amount: 1200 },
  { label: 'Netflix', date: 'Jan 14', amount: 15 },
  { label: 'Electricity', date: 'Jan 20', amount: 90 },
  { label: 'Gym', date: 'Jan 28', amount: 35 },
]
</script>

<template>
  <section class="max-w-6xl mx-auto px-6 py-24 grid lg:grid-cols-2 gap-16 items-center">
    <div class="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-4 order-2 lg:order-1">
      <span class="text-sm text-zinc-500 dark:text-zinc-400">Upcoming renewals</span>
      <div v-for="item in renewals" :key="item.label" class="flex items-center justify-between text-sm py-2 border-b border-zinc-100 dark:border-white/5 last:border-0">
        <div class="flex items-center gap-3">
          <span class="font-mono text-xs text-zinc-400 dark:text-zinc-500 w-12">{{ item.date }}</span>
          <span class="text-zinc-700 dark:text-zinc-300">{{ item.label }}</span>
        </div>
        <span class="font-mono tabular-nums text-zinc-900 dark:text-white">
          {{ item.amount.toLocaleString('en-US', { style: 'currency', currency: 'EUR' }) }}
        </span>
      </div>
    </div>

    <div class="flex flex-col gap-5 text-center lg:text-left order-1 lg:order-2">
      <span class="text-xs font-mono uppercase tracking-widest text-royalblue-600 dark:text-royalblue-400 mx-auto lg:mx-0">
        Fixed costs
      </span>
      <h2 class="font-display text-3xl lg:text-4xl font-semibold tracking-tight text-zinc-900 dark:text-white">
        Never get surprised by a renewal again.
      </h2>
      <p class="text-zinc-600 dark:text-zinc-400 max-w-md mx-auto lg:mx-0">
        Set the amount and renewal date once for rent, subscriptions, or insurance — see exactly what's coming out of your account and when.
      </p>
    </div>
  </section>
</template>

<style scoped></style>