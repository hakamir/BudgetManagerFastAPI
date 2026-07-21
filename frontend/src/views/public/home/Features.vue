<script setup lang="ts">
const features = [
  { title: 'Real-time sync', desc: "Each transaction appears instantly, not at the end of the month." },
  { title: 'Smart categories', desc: "Your expenses are automatically categorized — rent, groceries, hobbies." },
  { title: 'Shared budgets', desc: "Manage a shared budget with your partner or roommate." },
  { title: 'Forecasts', desc: "Anticipate your end-of-month balance before it's too late." },
]
</script>

<template>
  <section class="max-w-6xl mx-auto px-6 py-20 grid sm:grid-cols-2 lg:grid-cols-4 gap-8">
    <div v-for="f in features" :key="f.title" class="flex flex-col gap-2">
      <h3 class="font-display text-lg font-semibold text-zinc-900 dark:text-white">{{ f.title }}</h3>
      <p class="text-sm text-zinc-600 dark:text-zinc-400">{{ f.desc }}</p>
    </div>
  </section>
</template>

<style scoped></style>