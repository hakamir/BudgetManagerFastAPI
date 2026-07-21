<script setup lang="ts">
const yourShare = 62
const partnerShare = 38
const owed = 84.5 // positif = on vous doit, négatif = vous devez
</script>

<template>
  <div class="lg:col-span-1 rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-4">
    <span class="text-sm text-zinc-500 dark:text-zinc-400">Shared with Jamie</span>

    <div class="h-2.5 w-full rounded-full overflow-hidden flex">
      <div class="bg-royalblue-500" :style="{ width: yourShare + '%' }" />
      <div class="bg-mediumpurple-400" :style="{ width: partnerShare + '%' }" />
    </div>
    <div class="flex items-center justify-between text-xs font-mono">
      <span class="text-royalblue-600 dark:text-royalblue-400">You · {{ yourShare }}%</span>
      <span class="text-mediumpurple-500 dark:text-mediumpurple-400">Jamie · {{ partnerShare }}%</span>
    </div>

    <div class="flex items-center justify-between pt-3 border-t border-zinc-200 dark:border-white/10">
      <span class="text-sm text-zinc-600 dark:text-zinc-400">Jamie owes you</span>
      <span class="font-mono tabular-nums text-emerald-500 dark:text-emerald-400">
        {{ owed.toLocaleString('en-US', { style: 'currency', currency: 'EUR' }) }}
      </span>
    </div>
  </div>
</template>

<style scoped></style>