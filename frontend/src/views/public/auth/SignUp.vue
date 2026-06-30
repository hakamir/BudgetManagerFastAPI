<script setup lang="ts">
import {ref, computed} from 'vue'
import {useRouter} from 'vue-router'
import {useAuthStore} from "@stores/auth.ts";

const router = useRouter()
const authStore = useAuthStore()

const email = ref('')
const password = ref('')
const confirmPassword = ref('')

const passwordsMatch = computed(
    () => password.value.length === 0 || confirmPassword.value.length === 0 || password.value === confirmPassword.value
)

const isFormValid = computed(
    () => email.value.length > 0 && password.value.length >= 8 && password.value === confirmPassword.value
)

const handleSubmit = async () => {
  if (!isFormValid.value) return

  const success = await authStore.register({
    email: email.value,
    password: password.value,
  })

  if (success) {
    router.push('/login')
  }
}
</script>

<template>
  <div class="flex items-center justify-center px-4 py-16">
    <div class="w-full max-w-md flex flex-col gap-8">
      <div class="flex flex-col gap-2 text-center">
        <h1 class="text-4xl text-royalblue-500">Create your account</h1>
        <p class="text-lg text-gray-600">
          Start tracking your budget in real time.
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
            autocomplete="new-password"
            required
            minlength="8"
            placeholder="At least 8 characters"
            class="px-4 py-2.5 border border-gray-300 rounded-full focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition duration-200"
          />
        </div>

        <div class="flex flex-col gap-1.5">
          <label for="confirm-password" class="text-sm font-medium text-gray-700">Confirm password</label>
          <input
            id="confirm-password"
            v-model="confirmPassword"
            type="password"
            autocomplete="new-password"
            required
            placeholder="Re-enter your password"
            class="px-4 py-2.5 border rounded-full focus:outline-none focus:ring-2 focus:border-transparent transition duration-200"
            :class="passwordsMatch ? 'border-gray-300 focus:ring-blue-500' : 'border-red-400 focus:ring-red-400'"
          />
          <p v-if="!passwordsMatch" class="text-sm text-red-500 px-1">
            Passwords do not match.
          </p>
        </div>

        <p v-if="authStore.error" class="text-sm text-red-500 text-center">
          {{ authStore.error }}
        </p>

        <button
          type="submit"
          :disabled="!isFormValid || authStore.isLoading"
          class="text-white hover:text-blue-600 dark:hover:text-blue-900 hover:bg-white bg-blue-500 px-3 py-2.5 border border-transparent hover:border-blue-300 rounded-full duration-200 disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:bg-blue-500 disabled:hover:text-white"
        >
          {{ authStore.isLoading ? 'Creating account...' : 'Sign up' }}
        </button>
      </form>

      <p class="text-center text-gray-600">
        Already have an account?
        <RouterLink to="/login" class="text-royalblue-500 hover:underline">
          Log in
        </RouterLink>
      </p>
    </div>
  </div>
</template>


<style scoped></style>