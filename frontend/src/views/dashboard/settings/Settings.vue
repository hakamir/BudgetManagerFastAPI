<script setup lang="ts">
import {computed, ref} from 'vue'
import TextInput from "@components/inputs/TextInput.vue";
import {useUserStore} from "@stores/user.ts";
import AppSelect from "@components/inputs/AppSelect.vue";
import {currencies, locales, timezones} from "@utils/profileOptions.ts";
import type {Profile} from "@api/user.ts";
import {useAuthStore} from "@stores/auth.ts";
import {useRouter} from "vue-router";
import {Camera} from '@lucide/vue'
import AvatarModal from "@views/dashboard/settings/components/AvatarModal.vue";
import UserAvatar from "@views/dashboard/settings/components/UserAvatar.vue";

const router = useRouter()
const userStore = useUserStore()
const authStore = useAuthStore()

const user = computed(() => userStore.user)

const showAvatarModal = ref(false)
const displayName = computed(() => {
  const p = user.value?.profile
  return [p?.firstname, p?.lastname].filter(Boolean).join(' ') || user.value?.email || ''
})

const isValidProfile = computed(() => {
  return !!profile.value.firstname && !!profile.value.lastname
})

const profile = ref<Profile>({
  firstname: user.value?.profile.firstname ?? '',
  lastname: user.value?.profile.lastname ?? '',
  avatar_url: user.value?.profile.avatar_url ?? null,
  locale: user.value?.profile.locale ?? '',
  currency: user.value?.profile.currency ?? '',
  timezone: user.value?.profile.timezone ?? '',
  is_completed: false
})

const onUpdateProfile = async () => {
  if (!user.value || !isValidProfile.value) return

  const success = await userStore.updateUserProfile(profile.value)
  if (success) {
    console.log('Profile updated successfully')
  }
}

const currentPassword = ref('')
const newPassword = ref('')
const confirmPassword = ref('')

const isValidPassword = computed(() => {
  passwordChangeError.value = ''
  return !!currentPassword.value && !!newPassword.value && !!confirmPassword.value && newPassword.value === confirmPassword.value
})

const passwordChangeError = ref('')

const onUpdatePassword = async () => {
  try {
    passwordChangeError.value = ''
    await userStore.changeUserPassword({old_password: currentPassword.value, new_password: newPassword.value})
    await authStore.logout()
    router.push('/login')
  } catch (e: any) {
    const status = e.response?.status
    if (status == 422) passwordChangeError.value = 'Wrong password, or the new password must be 12 characters long.'
    if (status == 429) passwordChangeError.value = 'Too many requests, please try again later.'
  }
}
</script>

<template>
  <div class="flex flex-col gap-6 max-w-2xl">
    <h1 class="font-display text-2xl font-semibold text-zinc-900 dark:text-white">Settings</h1>

    <div v-if="user"
         class="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-5 z-10">
      <span class="text-sm text-zinc-500 dark:text-zinc-400">Profile</span>

      <div class="flex items-center gap-4">
        <button
            type="button"
            @click="showAvatarModal = true"
            aria-label="Change profile photo"
            class="group relative shrink-0 rounded-full focus-visible:outline-2 focus-visible:outline-offset-2
                   focus-visible:outline-royalblue-500"
        >
          <UserAvatar
              :src="user.profile.avatar_url"
              :name="displayName"
              class="size-20 text-2xl ring-1 ring-zinc-200 dark:ring-white/10 transition group-hover:brightness-90"
          />
          <span class="absolute -bottom-0.5 -right-0.5 flex size-7 items-center justify-center rounded-full
                       bg-royalblue-500 text-white border-2 border-white dark:border-zinc-900
                       group-hover:bg-royalblue-600 transition-colors">
            <Camera :size="14"/>
          </span>
        </button>
        <div class="flex flex-col min-w-0">
          <span class="font-medium text-zinc-900 dark:text-white truncate">{{ displayName }}</span>
          <span class="text-sm text-zinc-500 dark:text-zinc-400">Click the photo to change it.</span>
        </div>
      </div>

      <div class="flex flex-col gap-2">
        <label class="ps-1 text-sm text-zinc-800 dark:text-zinc-300">Email</label>
        <TextInput label="Email" v-model="user.email" disabled/>
      </div>
      <div class="flex flex-col gap-2">
        <label class="ps-1 text-sm text-zinc-800 dark:text-zinc-300">Firstname</label>
        <TextInput label="Firstname" v-model="profile.firstname"/>
      </div>
      <div class="flex flex-col gap-2">
        <label class="ps-1 text-sm text-zinc-800 dark:text-zinc-300">Lastname</label>
        <TextInput label="Lastname" v-model="profile.lastname"/>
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
        <div class="flex flex-col gap-1.5">
          <AppSelect v-model="profile.locale"
                     label="Language"
                     :options="locales"
          />
        </div>
      </div>
      <button @click="onUpdateProfile"
              :disabled="!isValidProfile"
              class="text-sm font-medium text-white bg-royalblue-500 hover:enabled:bg-royalblue-600 px-4 py-2.5
              rounded-full transition-colors duration-200 self-start disabled:opacity-50 disabled:cursor-not-allowed!
              disabled:bg-zinc-700">
        Save changes
      </button>
    </div>

    <div
        class="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-4">
      <span class="text-sm text-zinc-500 dark:text-zinc-400">Password</span>
      <div class="flex flex-col gap-4">
        <label class="ps-1 text-sm text-zinc-800 dark:text-zinc-300">Current password</label>
        <TextInput label="Current password" type="password" v-model="currentPassword"/>
        <label class="ps-1 text-sm text-zinc-800 dark:text-zinc-300">New password</label>
        <TextInput label="New password" type="password" v-model="newPassword"/>
        <label class="ps-1 text-sm text-zinc-800 dark:text-zinc-300">Confirm new password</label>
        <TextInput label="Confirm new password" type="password" v-model="confirmPassword"/>
      </div>
      <button @click="onUpdatePassword"
              :disabled="!isValidPassword"
              class="text-sm font-medium text-white bg-royalblue-500 hover:enabled:bg-royalblue-600 px-4 py-2.5
              rounded-full transition-colors duration-200 self-start disabled:opacity-50 disabled:cursor-not-allowed!
              disabled:bg-zinc-700">
        Change password
      </button>
      <span class="text-sm font-medium text-rose-700 dark:text-rose-400">{{ passwordChangeError }}</span>
    </div>

    <div
        class="rounded-2xl border border-rose-300 dark:border-rose-500/30 bg-rose-50 dark:bg-rose-500/5 p-6 flex items-center justify-between">
      <div class="flex flex-col">
        <span class="text-sm font-medium text-rose-700 dark:text-rose-400">Delete account</span>
        <span class="text-xs text-rose-600 dark:text-rose-400/70">This will permanently remove your data.</span>
      </div>
      <button class="text-sm font-medium text-rose-600 dark:text-rose-400 border border-rose-300
          dark:border-rose-500/40 hover:bg-rose-100 dark:hover:bg-rose-500/10 px-4 py-2 rounded-full
          transition-colors duration-200">
        Delete
      </button>
    </div>

    <AvatarModal v-model="showAvatarModal"/>
  </div>
</template>

<style scoped></style>