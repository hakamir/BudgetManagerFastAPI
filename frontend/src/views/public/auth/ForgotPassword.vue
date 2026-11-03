<script setup lang="ts">
import {computed, nextTick, onBeforeUnmount, ref} from 'vue'
import axios from 'axios'
import {forgotPasswordRequest} from '@api/auth.ts'

const RESEND_COOLDOWN_SECONDS = 60

// E-mail déjà saisi sur la page de connexion (transmis via history.state, pas dans l'URL).
function readPrefilledEmail(): string {
  const value = window.history.state?.email
  return typeof value === 'string' ? value.slice(0, 254) : ''
}

const email = ref(readPrefilledEmail())
const sentTo = ref('')
const isSent = ref(false)
const isLoading = ref(false)
const error = ref<string | null>(null)
const cooldown = ref(0)
const headingRef = ref<HTMLElement | null>(null)

let timer: ReturnType<typeof setInterval> | null = null

const isFormValid = computed(() => email.value.trim().length > 0)
const canResend = computed(() => cooldown.value === 0 && !isLoading.value)

function clearTimer() {
  if (timer !== null) {
    clearInterval(timer)
    timer = null
  }
}

function startCooldown() {
  clearTimer()
  cooldown.value = RESEND_COOLDOWN_SECONDS
  timer = setInterval(() => {
    cooldown.value -= 1
    if (cooldown.value <= 0) clearTimer()
  }, 1000)
}

onBeforeUnmount(clearTimer)

async function sendLink(address: string): Promise<boolean> {
  isLoading.value = true
  error.value = null

  try {
    await forgotPasswordRequest({email: address})
    return true
  } catch (err) {
    const status = axios.isAxiosError(err) ? err.response?.status : undefined

    if (status === 422) {
      error.value = 'Enter a valid email address.'
    } else if (status === 429) {
      error.value = 'Too many requests. Try again in a few minutes.'
    } else {
      error.value = 'Something went wrong. Please try again.'
    }
    return false
  } finally {
    isLoading.value = false
  }
}

async function handleSubmit() {
  if (!isFormValid.value || isLoading.value) return

  const address = email.value.trim()
  if (await sendLink(address)) {
    sentTo.value = address
    isSent.value = true
    startCooldown()
    await nextTick()
    headingRef.value?.focus() // annonce la confirmation aux lecteurs d'écran
  }
}

async function handleResend() {
  if (!canResend.value) return
  if (await sendLink(sentTo.value)) startCooldown()
}

function useAnotherEmail() {
  clearTimer()
  cooldown.value = 0
  error.value = null
  email.value = ''
  isSent.value = false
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
        <h1
            ref="headingRef"
            tabindex="-1"
            class="font-display text-4xl font-semibold tracking-tight text-zinc-900 dark:text-white focus:outline-none"
        >
          {{ isSent ? 'Check your email' : 'Forgot your password?' }}
        </h1>
        <p class="text-lg text-zinc-600 dark:text-zinc-400">
          <template v-if="isSent">
            If an account exists for
            <span class="font-medium text-zinc-900 dark:text-white break-all">{{ sentTo }}</span>,
            a reset link is on its way.
          </template>
          <template v-else>
            Enter your email and we'll send you a link to choose a new one.
          </template>
        </p>
      </div>

      <div
          class="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-8">
        <!-- Confirmation (identique que le compte existe ou non) -->
        <div v-if="isSent" class="flex flex-col gap-5">
          <p class="text-sm text-center text-zinc-600 dark:text-zinc-400">
            The link expires quickly and works only once. Can't find it? Check your spam folder.
          </p>

          <p v-if="error" role="alert" class="text-sm text-rose-500 dark:text-rose-400 text-center">
            {{ error }}
          </p>

          <button
              type="button"
              :disabled="!canResend"
              class="text-zinc-900 dark:text-white border border-zinc-300 dark:border-white/10 hover:bg-zinc-100 dark:hover:bg-white/5 px-3 py-2.5 rounded-full font-medium transition-colors duration-200 disabled:opacity-50 disabled:cursor-not-allowed"
              @click="handleResend"
          >
            {{ isLoading ? 'Sending...' : cooldown > 0 ? `Resend in ${cooldown}s` : 'Resend email' }}
          </button>

          <button
              type="button"
              class="text-sm text-royalblue-600 dark:text-royalblue-400 hover:underline font-medium"
              @click="useAnotherEmail"
          >
            Use a different email
          </button>
        </div>

        <!-- Formulaire -->
        <form v-else class="flex flex-col gap-5" @submit.prevent="handleSubmit">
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

          <p v-if="error" role="alert" class="text-sm text-rose-500 dark:text-rose-400 text-center">
            {{ error }}
          </p>

          <button
              type="submit"
              :disabled="!isFormValid || isLoading"
              class="text-white bg-royalblue-500 hover:bg-royalblue-600 px-3 py-2.5 rounded-full font-medium shadow-[0_0_20px_-4px_var(--color-royalblue-500)] transition-colors duration-200 disabled:opacity-50 disabled:cursor-not-allowed disabled:shadow-none"
          >
            {{ isLoading ? 'Sending...' : 'Send reset link' }}
          </button>
        </form>
      </div>

      <p class="text-center text-zinc-600 dark:text-zinc-400">
        Remembered it?
        <RouterLink to="/login" class="text-royalblue-600 dark:text-royalblue-400 hover:underline font-medium">
          Back to log in
        </RouterLink>
      </p>
    </div>
  </div>
</template>

<style scoped></style>