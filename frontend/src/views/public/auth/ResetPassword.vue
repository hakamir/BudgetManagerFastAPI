<script setup lang="ts">
import {computed, onMounted, ref} from 'vue'
import {useRoute, useRouter} from 'vue-router'
import axios from 'axios'
import {resetPasswordRequest} from '@api/auth.ts'
import {useAuthStore} from '@/stores/auth'

const MIN_LENGTH = 12
const MAX_LENGTH = 128

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

function readTokenFromHash(hash: string): string | null {
  const token = new URLSearchParams(hash.replace(/^#/, '')).get('token')
  return token && token.length > 0 ? token : null
}

const token = readTokenFromHash(route.hash)

const newPassword = ref('')
const confirmPassword = ref('')
const isLoading = ref(false)
const isSuccess = ref(false)
const isLinkInvalid = ref(token === null)
const error = ref<string | null>(null)

const isTooShort = computed(() => newPassword.value.length > 0 && newPassword.value.length < MIN_LENGTH)

const isMismatch = computed(() => confirmPassword.value.length > 0 && confirmPassword.value !== newPassword.value)

const isFormValid = computed(
    () =>
        newPassword.value.length >= MIN_LENGTH &&
        newPassword.value.length <= MAX_LENGTH &&
        newPassword.value === confirmPassword.value
)

onMounted(() => {
  // Remove token from URL and history
  router.replace({path: route.path, hash: ''})
})

async function handleSubmit() {
  if (!isFormValid.value || !token || isLoading.value) return

  isLoading.value = true
  error.value = null

  try {
    await resetPasswordRequest({token, new_password: newPassword.value})
    authStore.handleSessionExpired() // All sessions are revoked on the server
    newPassword.value = ''
    confirmPassword.value = ''
    isSuccess.value = true
  } catch (err) {
    const status = axios.isAxiosError(err) ? err.response?.status : undefined

    if (status === 400) {
      isLinkInvalid.value = true
    } else if (status === 422) {
      error.value = `Use between ${MIN_LENGTH} and ${MAX_LENGTH} characters.`
    } else if (status === 429) {
      error.value = 'Too many attempts. Try again in a few minutes.'
    } else {
      error.value = 'Something went wrong. Please try again.'
    }
  } finally {
    isLoading.value = false
  }
}
</script>

<template>
  <div
      class="relative min-h-screen flex items-center justify-center px-4 py-16 bg-white dark:bg-zinc-950 transition-colors duration-300 overflow-hidden">
    <RouterLink
        to="/"
        class="fixed top-6 left-6 lg:top-8 lg:left-8 z-10 p-4 rounded-full hover:bg-zinc-100 dark:hover:bg-white/5 transition-all duration-200 hover:-translate-y-0.5"
    >
      <img src="@/assets/logo.min.svg" alt="logo" class="w-9 h-9 lg:w-10 lg:h-10"/>
    </RouterLink>

    <div
        class="absolute -top-24 left-1/3 w-96 h-96 rounded-full bg-royalblue-500/15 dark:bg-royalblue-500/20 blur-3xl pointer-events-none"/>

    <div class="relative w-full max-w-md flex flex-col gap-8">
      <div class="flex flex-col gap-2 text-center">
        <template v-if="isSuccess">
          <h1 class="font-display text-4xl font-semibold tracking-tight text-zinc-900 dark:text-white">
            Password updated
          </h1>
          <p class="text-lg text-zinc-600 dark:text-zinc-400">
            You've been logged out on all devices. Log in with your new password.
          </p>
        </template>
        <template v-else-if="isLinkInvalid">
          <h1 class="font-display text-4xl font-semibold tracking-tight text-zinc-900 dark:text-white">
            This link is no longer valid
          </h1>
          <p class="text-lg text-zinc-600 dark:text-zinc-400">
            Reset links expire quickly and work only once. Request a new one to continue.
          </p>
        </template>
        <template v-else>
          <h1 class="font-display text-4xl font-semibold tracking-tight text-zinc-900 dark:text-white">
            Choose a new password
          </h1>
          <p class="text-lg text-zinc-600 dark:text-zinc-400">
            Use at least {{ MIN_LENGTH }} characters.
          </p>
        </template>
      </div>

      <div
          class="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-8">
        <RouterLink
            v-if="isSuccess"
            to="/login"
            class="block text-center text-white bg-royalblue-500 hover:bg-royalblue-600 px-3 py-2.5 rounded-full font-medium shadow-[0_0_20px_-4px_var(--color-royalblue-500)] transition-colors duration-200"
        >
          Log in
        </RouterLink>

        <RouterLink
            v-else-if="isLinkInvalid"
            to="/forgot-password"
            class="block text-center text-white bg-royalblue-500 hover:bg-royalblue-600 px-3 py-2.5 rounded-full font-medium shadow-[0_0_20px_-4px_var(--color-royalblue-500)] transition-colors duration-200"
        >
          Request a new link
        </RouterLink>

        <form v-else class="flex flex-col gap-5" @submit.prevent="handleSubmit">
          <div class="flex flex-col gap-1.5">
            <label for="new-password" class="text-sm font-medium text-zinc-700 dark:text-zinc-300">
              New password
            </label>
            <input
                id="new-password"
                v-model="newPassword"
                type="password"
                autocomplete="new-password"
                required
                :maxlength="MAX_LENGTH"
                placeholder="At least 12 characters"
                :aria-invalid="isTooShort"
                aria-describedby="new-password-hint"
                class="px-4 py-2.5 bg-white dark:bg-zinc-950/50 text-zinc-900 dark:text-white border border-zinc-300 dark:border-white/10 rounded-full focus:outline-none focus:ring-2 focus:ring-royalblue-500 focus:border-transparent transition duration-200 placeholder:text-zinc-400 dark:placeholder:text-zinc-600"
            />
            <p
                id="new-password-hint"
                class="text-xs px-4"
                :class="isTooShort ? 'text-rose-500 dark:text-rose-400' : 'text-zinc-500 dark:text-zinc-400'"
            >
              {{ newPassword.length }} / {{ MIN_LENGTH }} characters minimum
            </p>
          </div>

          <div class="flex flex-col gap-1.5">
            <label for="confirm-password" class="text-sm font-medium text-zinc-700 dark:text-zinc-300">
              Confirm new password
            </label>
            <input
                id="confirm-password"
                v-model="confirmPassword"
                type="password"
                autocomplete="new-password"
                required
                :maxlength="MAX_LENGTH"
                placeholder="Repeat your new password"
                :aria-invalid="isMismatch"
                aria-describedby="confirm-password-hint"
                class="px-4 py-2.5 bg-white dark:bg-zinc-950/50 text-zinc-900 dark:text-white border border-zinc-300 dark:border-white/10 rounded-full focus:outline-none focus:ring-2 focus:ring-royalblue-500 focus:border-transparent transition duration-200 placeholder:text-zinc-400 dark:placeholder:text-zinc-600"
            />
            <p
                v-if="isMismatch"
                id="confirm-password-hint"
                class="text-xs px-4 text-rose-500 dark:text-rose-400"
            >
              Passwords don't match.
            </p>
          </div>

          <p v-if="error" role="alert" class="text-sm text-rose-500 dark:text-rose-400 text-center">
            {{ error }}
          </p>

          <button
              type="submit"
              :disabled="!isFormValid || isLoading"
              class="text-white bg-royalblue-500 hover:bg-royalblue-600 px-3 py-2.5 rounded-full font-medium shadow-[0_0_20px_-4px_var(--color-royalblue-500)] transition-colors duration-200 disabled:opacity-50 disabled:cursor-not-allowed disabled:shadow-none"
          >
            {{ isLoading ? 'Saving...' : 'Save new password' }}
          </button>
        </form>
      </div>

      <p v-if="!isSuccess" class="text-center text-zinc-600 dark:text-zinc-400">
        Remembered it?
        <RouterLink to="/login" class="text-royalblue-600 dark:text-royalblue-400 hover:underline font-medium">
          Back to log in
        </RouterLink>
      </p>
    </div>
  </div>
</template>

<style scoped></style>