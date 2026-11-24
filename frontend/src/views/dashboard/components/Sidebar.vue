<script setup lang="ts">
import {useI18n} from 'vue-i18n'

defineProps<{ open: boolean }>()
const emit = defineEmits<{ close: [] }>()

const { t } = useI18n()

const navItems = [
  { label: 'dashboard.layout.sidebar.overview', to: '/dashboard/overview', color: 'bg-royalblue-500' },
  { label: 'dashboard.layout.sidebar.accounts', to: '/dashboard/accounts', color: 'bg-mediumpurple-400' },
  { label: 'dashboard.layout.sidebar.recurring', to: '/dashboard/recurring', color: 'bg-emerald-400' },
  { label: 'dashboard.layout.sidebar.shared', to: '/dashboard/shared', color: 'bg-dodgerblue-400' },
  { label: 'dashboard.layout.sidebar.settings', to: '/dashboard/settings', color: 'bg-rose-400' },
]
</script>

<template>
  <!-- Overlay mobile -->
  <Transition name="fade">
    <div
      v-if="open"
      class="fixed inset-0 z-40 bg-black/40 backdrop-blur-sm lg:hidden"
      @click="emit('close')"
    />
  </Transition>

  <aside
    class="fixed inset-y-0 left-0 z-50 w-64 flex flex-col gap-1 border-r border-zinc-200 dark:border-white/10 bg-zinc-50/95 dark:bg-zinc-900/95 lg:bg-zinc-50/80 dark:lg:bg-zinc-900/50 backdrop-blur-xl px-4 py-6 transition-transform duration-300 ease-out lg:translate-x-0"
    :class="open ? 'translate-x-0' : '-translate-x-full'"
  >
    <div class="flex items-center justify-between px-3 pb-6">
      <div class="flex items-center gap-2">
        <img src="@/assets/logo.min.svg" :alt="t('common.app.altLogo')" class="w-8 h-8" />
        <span class="font-display font-medium text-zinc-900 dark:text-white">{{ t('common.app.title') }}</span>
      </div>
      <button class="lg:hidden text-zinc-500 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-white p-1" @click="emit('close')">
        ✕
      </button>
    </div>

    <RouterLink
      v-for="item in navItems"
      :key="item.to"
      :to="item.to"
      class="flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium text-zinc-600 dark:text-zinc-400 hover:bg-white dark:hover:bg-white/5 hover:text-zinc-900 dark:hover:text-white transition-colors duration-150"
      active-class="!bg-white dark:!bg-white/10 !text-zinc-900 dark:!text-white"
      @click="emit('close')"
    >
      <span class="w-1.5 h-1.5 rounded-full" :class="item.color" />
      {{ t(item.label) }}
    </RouterLink>
  </aside>
</template>

<style scoped>
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}
.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>