<script setup lang="ts">
import {computed} from "vue";
import AppSelect from "@components/inputs/AppSelect.vue";
import {useUserStore} from "@stores/user.ts";
import {useRouter} from "vue-router";
import {CircleX} from "@lucide/vue";
import {useOnboardingStore} from "@stores/onboarding.ts";

const router = useRouter()
const profile = computed(() => userStore.user?.profile)

const timezones = [
  {value: "Europe/Paris", label: "Europe/Paris"},
  {value: "Europe/London", label: "Europe/London"},
  {value: "America/New_York", label: "America/New York"},
  {value: "America/Los_Angeles", label: "America/Los Angeles"},
  {value: "America/Chicago", label: "America/Chicago"},
  {value: "America/Anchorage", label: "America/Anchorage"},
]

const currencies = [
  {value: "EUR", label: "Euro (€)"},
  {value: "USD", label: "US Dollar ($)"},
  {value: "GBP", label: "British Pound (£)"},
  {value: "CHF", label: "Swiss Franc (CHF)"},
]

const locales = [
  {value: "fr-FR", label: "French"},
  {value: "en-US", label: "English"},
]


const isValid = computed(() => {
  return !!profile.value?.firstname && !!profile.value?.lastname
})

const userStore = useUserStore()
const onboardingStore = useOnboardingStore()

const handleSubmit = async () => {
  if (!profile.value || !isValid.value) return

  const success = await userStore.updateUserProfile(profile.value)
  if (success) {
    await onboardingStore.fetchOnboardingStatus(true)
    router.push({name: "onboarding-account"})
  }
}
</script>

<template>
  <div v-if="profile"
       class="rounded-3xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-2xl px-8 pt-8 pb-2 lg:px-10 lg:pt-10 flex flex-col gap-8">
    <div class="text-center flex flex-col gap-3">
      <div
          class="mx-auto w-16 h-16 rounded-2xl bg-royalblue-500/10 text-royalblue-500 flex items-center justify-center">
        <svg width="30" height="30" viewBox="0 0 24 24" fill="none"
             stroke="currentColor" stroke-width="2" stroke-linecap="round">
          <path d="M20 21a8 8 0 0 0-16 0"/>
          <circle cx="12" cy="7" r="4"/>
        </svg>
      </div>
      <h1 class="font-display text-4xl font-semibold tracking-tight text-zinc-900 dark:text-white">
        Welcome
      </h1>
      <p class="text-lg text-zinc-600 dark:text-zinc-400 max-w-lg mx-auto">
        Before accessing your dashboard, let's configure your profile.
      </p>
    </div>
    <form
        class="flex flex-col gap-6"
        @submit.prevent="handleSubmit">
      <div class="grid lg:grid-cols-2 gap-5">
        <div class="flex flex-col gap-1.5">
          <label
              class="text-sm font-medium text-zinc-700 dark:text-zinc-300">
            First name
          </label>
          <input
              v-model="profile.firstname"
              type="text"
              placeholder="John"
              class="px-4 py-2.5 bg-white dark:bg-zinc-950/50 border border-zinc-300 dark:border-white/10 rounded-full focus:outline-none focus:ring-2 focus:ring-royalblue-500 transition text-zinc-900 dark:text-white"/>
        </div>

        <div class="flex flex-col gap-1.5">
          <label
              class="text-sm font-medium text-zinc-700 dark:text-zinc-300">
            Last name
          </label>
          <input
              v-model="profile.lastname"
              type="text"
              placeholder="Doe"
              class="px-4 py-2.5 bg-white dark:bg-zinc-950/50 border border-zinc-300 dark:border-white/10 rounded-full focus:outline-none focus:ring-2 focus:ring-royalblue-500 transition text-zinc-900 dark:text-white"/>
        </div>
      </div>

      <div class="grid lg:grid-cols-2 gap-5">
        <div class="flex flex-col gap-1.5">
          <AppSelect
              v-model="profile.currency"
              label="Currency"
              :options="currencies"
          />
        </div>
        <div class="flex flex-col gap-1.5">
          <AppSelect
              v-model="profile.timezone"
              label="Timezone"
              searchable
              :options="timezones"
          />
        </div>
      </div>

      <div class="flex flex-col gap-1.5">
        <AppSelect v-model="profile.locale"
                   label="Language"
                   :options="locales"
        />
      </div>

      <button
          type="submit"
          :disabled="!isValid"
          class="mt-2 bg-royalblue-500 hover:bg-royalblue-600 disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-full py-3 font-medium transition-colors duration-200 shadow-[0_0_20px_-4px_var(--color-royalblue-500)]">
        <span>Continue</span>
      </button>
      <div class="min-h-14">
        <Transition
            enter-active-class="transition-all duration-200"
            leave-active-class="transition-all duration-150"
            enter-from-class="opacity-0 -translate-y-2"
            leave-to-class="opacity-0 -translate-y-2"
        >
          <div
              v-if="userStore.error"
              class="flex items-center gap-3 rounded-2xl border border-rose-200 dark:border-rose-500/20 bg-rose-50/70 dark:bg-rose-500/10 backdrop-blur-xl px-4 py-3"
          >
            <CircleX class="w-5 h-5 shrink-0 text-rose-500 dark:text-rose-400"/>
            <p class="text-sm text-rose-700 dark:text-rose-300">
              {{ userStore.error }}
            </p>
          </div>
        </Transition>
      </div>
    </form>

  </div>

</template>

<style scoped>
</style>