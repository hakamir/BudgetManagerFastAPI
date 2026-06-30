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
  <div class="flex items-center justify-center px-4 py-16">
    <div class="w-full max-w-md flex flex-col gap-8">
      <div class="flex flex-col gap-2 text-center">
        <h1 class="text-4xl text-royalblue-500">Welcome back</h1>
        <p class="text-lg text-gray-600">
          Log in to keep track of your budget.
        </p>
      </div>

      <form class="flex flex-col gap-5" @submit.prevent="handleSubmit">
        <div class="flex flex-col gap-1.5">
          <label for="email" class="text-sm font-medium text-gray-700">Email</label>
          <input
              id="email"
              v-model="email"
              type="email"
              autocomplete="email"
              required
              placeholder="you@example.com"
              class="px-4 py-2.5 border border-gray-300 rounded-full focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition duration-200"
          />
        </div>

        <div class="flex flex-col gap-1.5">
          <label for="password" class="text-sm font-medium text-gray-700">Password</label>
          <input
              id="password"
              v-model="password"
              type="password"
              autocomplete="current-password"
              required
              placeholder="Your password"
              class="px-4 py-2.5 border border-gray-300 rounded-full focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition duration-200"
          />
        </div>

        <p v-if="authStore.error" class="text-sm text-red-500 text-center">
          {{ authStore.error }}
        </p>

        <button
            type="submit"
            :disabled="!isFormValid || authStore.isLoading"
            class="text-white hover:text-blue-600 dark:hover:text-blue-900 hover:bg-white bg-blue-500 px-3 py-2.5 border border-transparent hover:border-blue-300 rounded-full duration-200 disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:bg-blue-500 disabled:hover:text-white"
        >
          {{ authStore.isLoading ? 'Logging in...' : 'Log in' }}
        </button>
      </form>

      <p class="text-center text-gray-600">
        Don't have an account?
        <RouterLink to="/signup" class="text-royalblue-500 hover:underline">
          Sign up
        </RouterLink>
      </p>
    </div>
  </div>
</template>

<style scoped></style>