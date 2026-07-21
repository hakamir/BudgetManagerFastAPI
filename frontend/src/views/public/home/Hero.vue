<script setup lang="ts">
import { ref, onMounted } from 'vue'

const balance = ref(0)
const target = 2384.12

const transactions = [
  { label: 'Salary', amount: 2400, type: 'in' },
  { label: 'Rent', amount: -850, type: 'out' },
  { label: 'Groceries', amount: -64.3, type: 'out' },
]

function formatEUR(value: number) {
  return value.toLocaleString('fr-FR', { style: 'currency', currency: 'EUR' })
}

onMounted(() => {
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (reduceMotion) {
    balance.value = target
    return
  }
  const duration = 1200
  const start = performance.now()
  function tick(now: number) {
    const progress = Math.min((now - start) / duration, 1)
    const eased = 1 - Math.pow(1 - progress, 3)
    balance.value = +(eased * target).toFixed(2)
    if (progress < 1) requestAnimationFrame(tick)
  }
  requestAnimationFrame(tick)
})
</script>

<template>
  <div class="relative overflow-hidden">
    <!-- Glow décoratif en fond -->
    <div class="absolute -top-24 left-1/4 w-96 h-96 rounded-full bg-royalblue-500/20 dark:bg-royalblue-500/25 blur-3xl pointer-events-none" />
    <div class="absolute top-32 right-1/4 w-72 h-72 rounded-full bg-mediumpurple-400/10 dark:bg-mediumpurple-500/15 blur-3xl pointer-events-none" />

    <div class="relative grid lg:grid-cols-2 gap-16 items-center max-w-6xl mx-auto px-6 py-20">
      <!-- Colonne texte -->
      <div class="flex flex-col gap-6 text-center lg:text-left">
        <span class="text-xs font-mono uppercase tracking-widest text-royalblue-600 dark:text-royalblue-400 mx-auto lg:mx-0">
          Real-time budgeting
        </span>
        <h1 class="font-display text-4xl lg:text-6xl font-semibold tracking-tight text-zinc-900 dark:text-white leading-[1.1]">
          Your money, tracked the moment it moves.
        </h1>
        <p class="text-lg text-zinc-600 dark:text-zinc-400 max-w-md mx-auto lg:mx-0">
          Connect your accounts, automatically categorize your expenses, and watch your budget update in real time—not just once a month.
        </p>
        <div class="flex items-center justify-center lg:justify-start gap-4 mt-2">
          <RouterLink to="/signup"
            class="text-white bg-royalblue-500 hover:bg-royalblue-600 px-6 py-3 rounded-full font-medium shadow-[0_0_24px_-4px_var(--color-royalblue-500)] transition-colors duration-200">
            Sign up free
          </RouterLink>
          <a href="#how-it-works"
            class="text-zinc-700 dark:text-zinc-300 hover:text-royalblue-600 dark:hover:text-royalblue-400 font-medium px-2 py-3 transition-colors duration-200">
            See how it works →
          </a>
        </div>
      </div>

      <!-- Carte signature : solde en temps réel -->
      <div class="relative mx-auto w-full max-w-sm">
        <div class="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-5">
          <div class="flex items-center justify-between">
            <span class="text-sm text-zinc-500 dark:text-zinc-400">Total balance</span>
            <span class="text-xs font-mono text-emerald-500 dark:text-emerald-400">● live</span>
          </div>

          <span class="font-mono text-4xl font-medium tabular-nums text-zinc-900 dark:text-white">
            {{ formatEUR(balance) }}
          </span>

          <div class="flex flex-col gap-3 pt-2 border-t border-zinc-200 dark:border-white/10">
            <div v-for="tx in transactions" :key="tx.label" class="flex items-center justify-between text-sm">
              <span class="text-zinc-600 dark:text-zinc-400">{{ tx.label }}</span>
              <span class="font-mono tabular-nums"
                :class="tx.type === 'in' ? 'text-emerald-500 dark:text-emerald-400' : 'text-rose-500 dark:text-rose-400'">
                {{ tx.amount > 0 ? '+' : '' }}{{ formatEUR(tx.amount) }}
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
</style>