<script setup lang="ts">
import { ref } from 'vue'

const email = ref('alex@example.com')
const notifyRenewals = ref(true)
const notifyOverBudget = ref(true)
</script>

<template>
  <div class="flex flex-col gap-6 max-w-2xl">
    <h1 class="font-display text-2xl font-semibold text-zinc-900 dark:text-white">Settings</h1>

    <div class="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-5">
      <span class="text-sm text-zinc-500 dark:text-zinc-400">Profile</span>
      <div class="flex flex-col gap-1.5">
        <label for="email" class="text-sm font-medium text-zinc-700 dark:text-zinc-300">Email</label>
        <input
          id="email"
          v-model="email"
          type="email"
          class="px-4 py-3 bg-zinc-100 dark:bg-white/5 text-zinc-900 dark:text-white border border-transparent rounded-xl focus:outline-none focus:ring-2 focus:ring-royalblue-500/60 transition duration-200"
        />
      </div>
      <button class="text-sm font-medium text-white bg-royalblue-500 hover:bg-royalblue-600 px-4 py-2.5 rounded-full transition-colors duration-200 self-start">
        Save changes
      </button>
    </div>

    <div class="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-4">
      <span class="text-sm text-zinc-500 dark:text-zinc-400">Notifications</span>
      <label class="flex items-center justify-between text-sm text-zinc-700 dark:text-zinc-300">
        Remind me before a subscription renews
        <input type="checkbox" v-model="notifyRenewals" class="accent-royalblue-500 w-4 h-4" />
      </label>
      <label class="flex items-center justify-between text-sm text-zinc-700 dark:text-zinc-300">
        Alert me when a category goes over budget
        <input type="checkbox" v-model="notifyOverBudget" class="accent-royalblue-500 w-4 h-4" />
      </label>
    </div>

    <div class="rounded-2xl border border-rose-300 dark:border-rose-500/30 bg-rose-50 dark:bg-rose-500/5 p-6 flex items-center justify-between">
      <div class="flex flex-col">
        <span class="text-sm font-medium text-rose-700 dark:text-rose-400">Delete account</span>
        <span class="text-xs text-rose-600 dark:text-rose-400/70">This will permanently remove your data.</span>
      </div>
      <button class="text-sm font-medium text-rose-600 dark:text-rose-400 border border-rose-300 dark:border-rose-500/40 hover:bg-rose-100 dark:hover:bg-rose-500/10 px-4 py-2 rounded-full transition-colors duration-200">
        Delete
      </button>
    </div>
  </div>
</template>

<style scoped></style>