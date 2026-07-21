<script setup lang="ts">
const faqs = [
  {
    q: 'How does the automatic split work?',
    a: 'You choose which income sources count toward the split — like your salary, excluding bonuses or meal vouchers. The app calculates each person\'s share of shared expenses based on that ratio.',
  },
  {
    q: 'Can we set our own split instead?',
    a: 'Yes. Either person can propose a manual ratio, and it only applies once the other person confirms it.',
  },
  {
    q: 'Is my financial data secure?',
    a: 'Your data is encrypted and never shared with third parties. You control exactly what\'s visible to a linked budget partner.',
  },
  {
    q: 'Is Budget Manager free?',
    a: 'Yes, core budgeting and shared expenses are free. Bank sync and advanced forecasting are part of our upcoming premium plan.',
  },
]
</script>

<template>
  <section class="max-w-3xl mx-auto px-6 py-24">
    <h2 class="font-display text-3xl lg:text-4xl font-semibold tracking-tight text-zinc-900 dark:text-white text-center mb-12">
      Frequently asked questions
    </h2>

    <div class="flex flex-col gap-3">
      <details v-for="faq in faqs" :key="faq.q" class="group rounded-xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl px-5 py-4">
        <summary class="flex items-center justify-between cursor-pointer font-medium text-zinc-900 dark:text-white list-none">
          {{ faq.q }}
          <span class="text-royalblue-500 group-open:rotate-45 transition-transform duration-200">+</span>
        </summary>
        <p class="text-sm text-zinc-600 dark:text-zinc-400 mt-3">{{ faq.a }}</p>
      </details>
    </div>
  </section>
</template>

<style scoped></style>