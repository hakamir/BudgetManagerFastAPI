<script setup lang="ts">
import {computed} from 'vue'
import TextInput from "@components/inputs/TextInput.vue";
import {useUserStore} from "@stores/user.ts";

const userStore = useUserStore()

const user = computed(() => userStore.user)
</script>

<template>
  <div class="flex flex-col gap-6 max-w-2xl">
    <h1 class="font-display text-2xl font-semibold text-zinc-900 dark:text-white">Settings</h1>

    <div v-if="user"
         class="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-5">
      <span class="text-sm text-zinc-500 dark:text-zinc-400">Profile</span>
      <div class="flex flex-col gap-2">
        <label class="ps-1 text-sm text-zinc-800 dark:text-zinc-300">Email</label>
        <TextInput label="Email" v-model="user.email" disabled/>
      </div>
      <div class="flex flex-col gap-2">
        <label class="ps-1 text-sm text-zinc-800 dark:text-zinc-300">Firstname</label>
        <TextInput label="Firstname" v-model="user.profile.firstname"/>
      </div>
      <div class="flex flex-col gap-2">
        <label class="ps-1 text-sm text-zinc-800 dark:text-zinc-300">Lastname</label>
        <TextInput label="Lastname" v-model="user.profile.lastname"/>
      </div>
      <button
          class="text-sm font-medium text-white bg-royalblue-500 hover:bg-royalblue-600 px-4 py-2.5 rounded-full transition-colors duration-200 self-start">
        Save changes
      </button>
    </div>

    <div class="rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-4">
      <span class="text-sm text-zinc-500 dark:text-zinc-400">Password</span>
      <div class="flex flex-col gap-4">
        <label class="ps-1 text-sm text-zinc-800 dark:text-zinc-300">Current password</label>
        <TextInput label="Current password" type="password"/>
        <label class="ps-1 text-sm text-zinc-800 dark:text-zinc-300">New password</label>
        <TextInput label="New password" type="password"/>
        <label class="ps-1 text-sm text-zinc-800 dark:text-zinc-300">Confirm new password</label>
        <TextInput label="Confirm new password" type="password"/>
      </div>
    </div>

    <div class="rounded-2xl border border-rose-300 dark:border-rose-500/30 bg-rose-50 dark:bg-rose-500/5 p-6 flex items-center justify-between">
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
  </div>
</template>

<style scoped></style>