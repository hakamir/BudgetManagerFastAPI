<script setup lang="ts">
defineProps<{ message: string, isDeleting?: boolean }>()
const emit = defineEmits<{ cancel: [], confirm: [] }>()
</script>

<template>
  <div class="flex items-center gap-3 rounded-xl border border-red-200 dark:border-red-900/40
              bg-red-50 dark:bg-red-900/10 p-3">
    <p class="text-sm text-red-700 dark:text-red-300 flex-1">{{ message }}</p>
    <div class="flex items-center gap-2 shrink-0">
      <button type="button" @click="emit('cancel')"
              class="text-xs px-3 py-1.5 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition">
        Cancel
      </button>
      <button type="button" :disabled="isDeleting" @click="emit('confirm')"
              class="text-xs font-medium px-3 py-1.5 rounded-full bg-red-500 text-white
                     disabled:opacity-50 hover:opacity-90 transition">
        Confirm
      </button>
    </div>
  </div>
</template>