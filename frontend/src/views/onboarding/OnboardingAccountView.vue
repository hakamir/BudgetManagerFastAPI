<script setup lang="ts">
import { ref, computed } from "vue"
import { useRouter } from "vue-router"
import AppSelect from "@components/inputs/AppSelect.vue"
import { useAccountStore } from "@stores/account.ts"
import {useOnboardingStore} from "@stores/onboarding.ts";

const router = useRouter()
const accountStore = useAccountStore()
const onboardingStore = useOnboardingStore()


const label = ref("")
const currency = ref("EUR")
const initialBalance = ref<number>(0)
const error = ref<string | null>(null)

const currencies = [
  { value: "EUR", label: "Euro (€)" },
  { value: "USD", label: "US Dollar ($)" },
  { value: "GBP", label: "British Pound (£)" },
  { value: "CHF", label: "Swiss Franc (CHF)" },
]

const isValid = computed(() => label.value.trim().length > 0)

const handleSubmit = async () => {
  if (!isValid.value) return
  error.value = null

  try {
    await accountStore.createUserAccount({
      label: label.value,
      currency: currency.value,
      initial_balance: initialBalance.value,
    })
    await onboardingStore.fetchOnboardingStatus(true)
    router.push("/dashboard")
  } catch (e) {
    error.value = "Cannot create account."
  }
}
</script>

<template>
  <div class="rounded-3xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-2xl px-8 pt-8 pb-8 lg:px-10 lg:pt-10 flex flex-col gap-8">
    <div class="text-center flex flex-col gap-3">
      <h1 class="font-display text-4xl font-semibold tracking-tight text-zinc-900 dark:text-white">
        Your first account
      </h1>
      <p class="text-lg text-zinc-600 dark:text-zinc-400 max-w-lg mx-auto">
        Add an account to start tracking your transactions.
      </p>
    </div>

    <form class="flex flex-col gap-6" @submit.prevent="handleSubmit">
      <div class="flex flex-col gap-1.5">
        <label class="text-sm font-medium text-zinc-700 dark:text-zinc-300">Account name</label>
        <input
          v-model="label"
          type="text"
          placeholder="Checking account"
          class="px-4 py-2.5 bg-white dark:bg-zinc-950/50 border border-zinc-300 dark:border-white/10 rounded-full focus:outline-none focus:ring-2 focus:ring-royalblue-500 transition text-zinc-900 dark:text-white"
        />
      </div>

      <div class="grid lg:grid-cols-2 gap-5">
        <AppSelect v-model="currency" label="Currency" :options="currencies" />
        <div class="flex flex-col gap-1.5">
          <label class="text-sm font-medium text-zinc-700 dark:text-zinc-300">Current balance</label>
          <input
            v-model.number="initialBalance"
            type="number"
            step="0.01"
            class="px-4 py-2.5 bg-white dark:bg-zinc-950/50 border border-zinc-300 dark:border-white/10 rounded-full focus:outline-none focus:ring-2 focus:ring-royalblue-500 transition text-zinc-900 dark:text-white"
          />
        </div>
      </div>

      <button
        type="submit"
        :disabled="!isValid"
        class="mt-2 bg-royalblue-500 hover:bg-royalblue-600 disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-full py-3 font-medium transition-colors duration-200 shadow-[0_0_20px_-4px_var(--color-royalblue-500)]"
      >
        Continue
      </button>

      <p v-if="error" class="text-sm text-rose-600 dark:text-rose-400 text-center">{{ error }}</p>
    </form>
  </div>
</template>