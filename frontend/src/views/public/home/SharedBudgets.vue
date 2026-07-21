<script setup lang="ts">
const shared = [
  {label: 'Rent', amount: 1200},
  {label: 'Groceries', amount: 480},
  {label: 'Electricity', amount: 90},
  {label: 'Netflix', amount: 15},
]

const total = shared.reduce((sum, item) => sum + item.amount, 0)
</script>

<template>
  <section class="max-w-6xl mx-auto px-6 py-24 grid lg:grid-cols-2 gap-16 items-center">
    <div class="flex flex-col gap-5 text-center lg:text-left">
      <span
          class="text-xs font-mono uppercase tracking-widest text-mediumpurple-500 dark:text-mediumpurple-400 mx-auto lg:mx-0">
        Shared budgets
      </span>
      <h2 class="font-display text-3xl lg:text-4xl font-semibold tracking-tight text-zinc-900 dark:text-white">
        Split shared costs, fairly.
      </h2>
      <p class="text-zinc-600 dark:text-zinc-400 max-w-md mx-auto lg:mx-0">
        Link your budget with a partner or roommate and split rent, groceries, and subscriptions based on what each of
        you earns — not a flat 50/50 that never quite feels right.
      </p>
      <ul class="flex flex-col gap-2 text-sm text-zinc-600 dark:text-zinc-400 text-left mx-auto lg:mx-0">
        <li class="flex gap-2"><span class="text-emerald-500">✓</span> Automatic split based on selected income sources
        </li>
        <li class="flex gap-2"><span class="text-emerald-500">✓</span> Exclude bonuses or meal vouchers from the
          calculation
        </li>
        <li class="flex gap-2"><span class="text-emerald-500">✓</span> Or set a manual ratio — both people confirm
          before it applies
        </li>
      </ul>
    </div>

    <div
        class="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-6">
      <div class="flex items-center justify-between text-sm">
        <span class="text-zinc-500 dark:text-zinc-400">Shared this month</span>
        <span class="font-mono text-zinc-900 dark:text-white tabular-nums">{{
            total.toLocaleString('en-US', {
              style: 'currency',
              currency: 'EUR'
            })
          }}</span>
      </div>

      <!-- Barre de répartition -->
      <div class="h-3 w-full rounded-full overflow-hidden flex">
        <div class="bg-royalblue-500" style="width: 62%"/>
        <div class="bg-mediumpurple-400" style="width: 38%"/>
      </div>
      <div class="flex items-center justify-between text-xs font-mono">
        <span class="text-royalblue-600 dark:text-royalblue-400">Alex · 62%</span>
        <span class="text-mediumpurple-500 dark:text-mediumpurple-400">Jamie · 38%</span>
      </div>

      <div class="flex flex-col gap-3 pt-3 border-t border-zinc-200 dark:border-white/10">
        <div v-for="item in shared" :key="item.label" class="flex items-center justify-between text-sm">
          <span class="text-zinc-600 dark:text-zinc-400">{{ item.label }}</span>
          <span class="font-mono tabular-nums text-zinc-900 dark:text-white">
            {{ item.amount.toLocaleString('en-US', {style: 'currency', currency: 'EUR'}) }}
          </span>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped></style>