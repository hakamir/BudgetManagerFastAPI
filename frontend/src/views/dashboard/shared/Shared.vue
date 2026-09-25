<script setup lang="ts">
import CheckboxField from "@components/inputs/CheckboxField.vue";

const yourShare = 62
const partnerShare = 38

const incomeSources = [
  {label: 'Salary', included: true},
  {label: 'Bonus', included: false},
  {label: 'Meal vouchers', included: false},
  {label: 'Rental income', included: true},
]

const sharedExpenses = [
  {label: 'Rent', amount: 1200},
  {label: 'Groceries', amount: 480},
  {label: 'Electricity', amount: 90},
  {label: 'Netflix', amount: 15},
]
</script>

<template>
  <div class="flex flex-col gap-6">
    <h1 class="font-display text-2xl font-semibold text-zinc-900 dark:text-white">Shared with Jamie</h1>

    <!-- Bannière de confirmation en attente -->
    <div
        class="rounded-2xl border border-royalblue-300 dark:border-royalblue-500/30 bg-royalblue-50 dark:bg-royalblue-500/10 px-5 py-4 flex items-center justify-between gap-4 flex-wrap">
      <p class="text-sm text-royalblue-700 dark:text-royalblue-300">
        Jamie proposed a manual split: <span class="font-mono">55% / 45%</span>. Confirm to apply it.
      </p>
      <div class="flex items-center gap-2">
        <button
            class="text-xs font-medium text-white bg-royalblue-500 hover:bg-royalblue-600 px-3 py-1.5 rounded-full transition-colors duration-200">
          Confirm
        </button>
        <button class="text-xs font-medium text-royalblue-700 dark:text-royalblue-300 hover:underline px-2">
          Decline
        </button>
      </div>
    </div>

    <div class="grid lg:grid-cols-2 gap-6">
      <!-- Répartition actuelle -->
      <div
          class="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-4">
        <span class="text-sm text-zinc-500 dark:text-zinc-400">Current split (automatic, income-based)</span>
        <div class="h-2.5 w-full rounded-full overflow-hidden flex">
          <div class="bg-royalblue-500" :style="{ width: yourShare + '%' }"/>
          <div class="bg-mediumpurple-400" :style="{ width: partnerShare + '%' }"/>
        </div>
        <div class="flex items-center justify-between text-xs font-mono">
          <span class="text-royalblue-600 dark:text-royalblue-400">You · {{ yourShare }}%</span>
          <span class="text-mediumpurple-500 dark:text-mediumpurple-400">Jamie · {{ partnerShare }}%</span>
        </div>

        <div class="flex flex-col gap-2 pt-3 border-t border-zinc-200 dark:border-white/10">
          <span class="text-xs text-zinc-500 dark:text-zinc-500 mb-1">Income sources counted for you</span>
          <CheckboxField
              v-for="src in incomeSources"
              :key="src.label"
              :label="src.label"
              v-model="src.included"
          />
        </div>

        <button class="text-sm font-medium text-royalblue-600 dark:text-royalblue-400 hover:underline self-start">
          Propose a manual split instead
        </button>
      </div>

      <!-- Dépenses partagées -->
      <div
          class="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-3">
        <span class="text-sm text-zinc-500 dark:text-zinc-400">Shared expenses this month</span>
        <div v-for="item in sharedExpenses" :key="item.label" class="flex items-center justify-between text-sm py-1.5">
          <span class="text-zinc-700 dark:text-zinc-300">{{ item.label }}</span>
          <span class="font-mono tabular-nums text-zinc-900 dark:text-white">
            {{ item.amount.toLocaleString('en-US', {style: 'currency', currency: 'EUR'}) }}
          </span>
        </div>
        <div class="flex items-center justify-between pt-3 border-t border-zinc-200 dark:border-white/10">
          <span class="text-sm text-zinc-600 dark:text-zinc-400">Jamie owes you</span>
          <span class="font-mono tabular-nums text-emerald-500 dark:text-emerald-400">€84.50</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped></style>