<script setup lang="ts">
import {ref, onMounted, onUnmounted, computed} from 'vue'
import {useI18n} from 'vue-i18n'
import {useRouter} from 'vue-router'
import {useAuthStore} from '@/stores/auth'
import {useUserStore} from '@/stores/user'
import UserAvatar from "@views/dashboard/settings/components/UserAvatar.vue";

const { t } = useI18n()

const router = useRouter()
const authStore = useAuthStore()
const userStore = useUserStore()

const profile = computed(() => userStore.user?.profile)

const open = ref(false)
const menuRef = ref<HTMLElement | null>(null)

function toggle() {
  open.value = !open.value
}

function close() {
  open.value = false
}

function handleClickOutside(event: MouseEvent) {
  if (menuRef.value && !menuRef.value.contains(event.target as Node)) {
    close()
  }
}

const displayName = computed(() => {
  return [profile.value?.firstname, profile.value?.lastname].filter(Boolean).join(' ') || '?'
})

async function handleLogout() {
  close()
  await authStore.logout()
  router.push('/login')
}

onMounted(() => document.addEventListener('click', handleClickOutside))
onUnmounted(() => document.removeEventListener('click', handleClickOutside))
</script>

<template>
  <div ref="menuRef" class="relative">
    <button
        @click="toggle"
        aria-label="Open user menu"
        class="group relative shrink-0 rounded-full focus-visible:outline-2 focus-visible:outline-offset-2
               focus-visible:outline-royalblue-500"
    >
      <UserAvatar :src="profile?.avatar_url"
                  :name="displayName"
                  class="size-10 ring-1 ring-zinc-200 dark:ring-white/10 transition group-hover:brightness-90"
      />
    </button>

    <Transition name="menu">
      <div
          v-if="open"
          class="absolute right-0 mt-2 w-56 rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/95 dark:bg-zinc-900/95 backdrop-blur-xl shadow-xl p-1.5 flex flex-col gap-0.5"
      >
        <div class="px-3 py-2 flex flex-col">
          <span class="text-sm font-medium text-zinc-900 dark:text-white">
            {{ profile?.firstname }} {{ profile?.lastname }}
          </span>
          <span class="text-xs text-zinc-500 dark:text-zinc-400">{{ userStore.user?.email }}</span>
        </div>

        <div class="h-px bg-zinc-100 dark:bg-white/5 my-1"/>

        <RouterLink
            to="/dashboard/settings"
            @click="close"
            class="flex items-center gap-2.5 px-3 py-2 rounded-xl text-sm text-zinc-700 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-white/5 transition-colors duration-150"
        >
          {{ t('dashboard.layout.userMenu.settings') }}
        </RouterLink>

        <RouterLink
            to="/dashboard/shared"
            @click="close"
            class="flex items-center gap-2.5 px-3 py-2 rounded-xl text-sm text-zinc-700 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-white/5 transition-colors duration-150"
        >
          {{ t('dashboard.layout.userMenu.shared') }}
        </RouterLink>

        <div class="h-px bg-zinc-100 dark:bg-white/5 my-1"/>

        <button
            @click="handleLogout"
            class="flex items-center gap-2.5 px-3 py-2 rounded-xl text-sm text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-500/10 transition-colors duration-150 text-left"
        >
          {{ t('dashboard.layout.userMenu.logout') }}
        </button>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.menu-enter-active,
.menu-leave-active {
  transition: opacity 0.15s ease, transform 0.15s ease;
}
.menu-enter-from,
.menu-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}
</style>