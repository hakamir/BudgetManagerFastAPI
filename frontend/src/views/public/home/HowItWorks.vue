<script setup lang="ts">
const steps = [
  {
    number: '01',
    title: 'Add your income and expenses',
    desc: 'Log your salary, side income, and daily spending — sorted into categories automatically.',
  },
  {
    number: '02',
    title: 'Set up recurring bills',
    desc: 'Rent, Netflix, insurance — define the amount and renewal date once, we track the rest.',
  },
  {
    number: '03',
    title: 'Invite someone to split costs',
    desc: 'Link a budget with your partner or roommate and share expenses based on income or a custom ratio.',
  },
]
</script>

<template>
  <section class="max-w-6xl mx-auto px-6 py-24">
    <h2 class="font-display text-3xl lg:text-4xl font-semibold tracking-tight text-zinc-900 dark:text-white text-center mb-16">
      Up and running in three steps
    </h2>

    <div class="grid md:grid-cols-3 gap-10">
      <div v-for="step in steps" :key="step.number" class="flex flex-col gap-3 text-center md:text-left">
        <span class="font-mono text-sm text-royalblue-500 dark:text-royalblue-400">{{ step.number }}</span>
        <h3 class="font-display text-xl font-semibold text-zinc-900 dark:text-white">{{ step.title }}</h3>
        <p class="text-sm text-zinc-600 dark:text-zinc-400">{{ step.desc }}</p>
      </div>
    </div>
  </section>
</template>

<style scoped></style>