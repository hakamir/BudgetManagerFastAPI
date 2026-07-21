<script setup lang="ts">
import Header from "@components/layout/header/Header.vue";
import Hero from "@views/public/home/Hero.vue";
import Features from "@views/public/home/Features.vue";
import SharedBudgets from "@views/public/home/SharedBudgets.vue";
import HowItWorks from "@views/public/home/HowItWorks.vue";
import RecurringExpenses from "@views/public/home/RecurringExpenses.vue";
import FAQ from "@views/public/home/FAQ.vue";
import CtaBanner from "@views/public/home/CtaBanner.vue";
</script>

<template>
  <div class="min-h-screen bg-white dark:bg-zinc-950 transition-colors duration-300">
    <Header />
    <main class="pt-20">
      <Hero />
      <Features />
      <SharedBudgets />
      <HowItWorks />
      <RecurringExpenses />
      <FAQ />
      <CtaBanner />
    </main>
  </div>
</template>

<style scoped></style>