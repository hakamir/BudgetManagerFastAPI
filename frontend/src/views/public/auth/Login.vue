<script setup lang="ts">
import {ref, computed} from 'vue'
import {useRouter} from 'vue-router'
import {useAuthStore} from '@/stores/auth'

const router = useRouter()
const authStore = useAuthStore()

const email = ref('')
const password = ref('')

const isFormValid = computed(
    () => email.value.length > 0 && password.value.length > 0
)

async function handleSubmit() {
  if (!isFormValid.value) return

  const success = await authStore.login({
    email: email.value,
    password: password.value,
  })

  if (success) {
    router.push('/dashboard')
  }
}
</script>

<template>
  <div
      class="relative min-h-screen flex items-center justify-center px-4 py-16 bg-white dark:bg-zinc-950 transition-colors duration-300 overflow-hidden">
    <!-- Logo retour accueil -->
    <RouterLink
        to="/"
        class="fixed top-6 left-6 lg:top-8 lg:left-8 z-10 p-4 rounded-full hover:bg-zinc-100 dark:hover:bg-white/5 transition-all duration-200 hover:-translate-y-0.5"
    >
      <img src="@/assets/logo.min.svg" alt="logo" class="w-9 h-9 lg:w-10 lg:h-10"/>
    </RouterLink>

    <!-- Glow décoratif, cohérent avec le Hero -->
    <div
        class="absolute -top-24 left-1/3 w-96 h-96 rounded-full bg-royalblue-500/15 dark:bg-royalblue-500/20 blur-3xl pointer-events-none"/>

    <div class="relative w-full max-w-md flex flex-col gap-8">
      <div class="flex flex-col gap-2 text-center">
        <h1 class="font-display text-4xl font-semibold tracking-tight text-zinc-900 dark:text-white">Welcome back</h1>
        <p class="text-lg text-zinc-600 dark:text-zinc-400">
          Log in to keep track of your budget.
        </p>
      </div>

      <div
          class="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-8">
        <form class="flex flex-col gap-5" @submit.prevent="handleSubmit">
          <div class="flex flex-col gap-1.5">
            <label for="email" class="text-sm font-medium text-zinc-700 dark:text-zinc-300">Email</label>
            <input
                id="email"
                v-model="email"
                type="email"
                autocomplete="email"
                required
                placeholder="you@example.com"
                class="px-4 py-2.5 bg-white dark:bg-zinc-950/50 text-zinc-900 dark:text-white border border-zinc-300 dark:border-white/10 rounded-full focus:outline-none focus:ring-2 focus:ring-royalblue-500 focus:border-transparent transition duration-200 placeholder:text-zinc-400 dark:placeholder:text-zinc-600"
            />
          </div>

          <div class="flex flex-col gap-1.5">
            <label for="password" class="text-sm font-medium text-zinc-700 dark:text-zinc-300">Password</label>
            <input
                id="password"
                v-model="password"
                type="password"
                autocomplete="current-password"
                required
                placeholder="Your password"
                class="px-4 py-2.5 bg-white dark:bg-zinc-950/50 text-zinc-900 dark:text-white border border-zinc-300 dark:border-white/10 rounded-full focus:outline-none focus:ring-2 focus:ring-royalblue-500 focus:border-transparent transition duration-200 placeholder:text-zinc-400 dark:placeholder:text-zinc-600"
            />
          </div>
          <RouterLink
              :to="{ name: 'forgot-password', state: { email: email.trim() } }"
              class="self-end px-4 text-sm text-royalblue-600 dark:text-royalblue-400 hover:underline font-medium"
          >
            Forgot password?
          </RouterLink>
          <p v-if="authStore.error" class="text-sm text-rose-500 dark:text-rose-400 text-center">
            {{ authStore.error }}
          </p>

          <button
              type="submit"
              :disabled="!isFormValid || authStore.isLoading"
              class="text-white bg-royalblue-500 hover:bg-royalblue-600 px-3 py-2.5 rounded-full font-medium shadow-[0_0_20px_-4px_var(--color-royalblue-500)] transition-colors duration-200 disabled:opacity-50 disabled:cursor-not-allowed disabled:shadow-none"
          >
            {{ authStore.isLoading ? 'Logging in...' : 'Log in' }}
          </button>
        </form>
      </div>

      <p class="text-center text-zinc-600 dark:text-zinc-400">
        Don't have an account?
        <RouterLink to="/signup" class="text-royalblue-600 dark:text-royalblue-400 hover:underline font-medium">
          Sign up
        </RouterLink>
      </p>
    </div>
  </div>
</template>

<style scoped></style>