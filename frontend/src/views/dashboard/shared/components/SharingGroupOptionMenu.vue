<script setup lang="ts">
import {ref, onMounted, onUnmounted} from 'vue'
import {Ellipsis} from "@lucide/vue";
import type {SharingGroupOut} from "@api/sharing.ts";


const open = ref(false)
const menuRef = ref<HTMLElement | null>(null)

const props = defineProps<{
  group: SharingGroupOut
}>()

const emit = defineEmits<{
  (e: 'delete', group: SharingGroupOut): void
  (e: 'invite', group: SharingGroupOut): void
}>()

const toggle = () => {
  open.value = !open.value
}

const close = () => {
  open.value = false
}

const handleClickOutside = (event: MouseEvent) => {
  if (menuRef.value && !menuRef.value.contains(event.target as Node)) {
    close()
  }
}

const handleDelete = async () => {
  close()
  emit('delete', props.group)
}

const handleInviteMember = async () => {
  close()
  emit('invite', props.group)
}

onMounted(() => document.addEventListener('click', handleClickOutside))
onUnmounted(() => document.removeEventListener('click', handleClickOutside))
</script>

<template>
  <div ref="menuRef" class="relative">
    <button @click.stop="toggle"
            class="flex items-center gap-2 border border-transparent hover:border-zinc-200 hover:dark:border-zinc-700 hover:dark:bg-zinc-800 rounded-xl p-1">
      <Ellipsis/>
    </button>

    <Transition name="menu">
      <div
          v-if="open"
          class="absolute right-0 mt-2 w-56 rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/95 dark:bg-zinc-900/95 backdrop-blur-xl shadow-xl p-1.5 flex flex-col gap-0.5"
      >
        <button @click.stop="handleInviteMember"
                class="flex items-center gap-2.5 px-3 py-2 rounded-xl text-sm text-blue-600 dark:text-blue-300 hover:bg-blue-50 dark:hover:bg-blue-500/10 transition-colors duration-150 text-left">
          Invite new member
        </button>

        <div class="h-px bg-zinc-100 dark:bg-white/5 my-1"/>

        <button
            @click.stop="handleDelete"
            class="flex items-center gap-2.5 px-3 py-2 rounded-xl text-sm text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-500/10 transition-colors duration-150 text-left"
        >
          Delete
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