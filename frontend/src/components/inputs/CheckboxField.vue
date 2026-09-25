<script setup lang="ts">
defineProps<{
  modelValue: boolean
  label: string
}>()

defineEmits<{ 'update:modelValue': [value: boolean] }>()
</script>

<template>
  <label class="flex items-center gap-2.5 text-sm text-zinc-700 dark:text-zinc-300 cursor-pointer select-none group">
    <span class="relative flex items-center justify-center w-5 h-5 shrink-0">
      <input
        type="checkbox"
        :checked="modelValue"
        @change="$emit('update:modelValue', ($event.target as HTMLInputElement).checked)"
        class="peer absolute inset-0 opacity-0 cursor-pointer"
      />
      <span
        class="w-5 h-5 rounded-md border border-zinc-300 dark:border-white/15 bg-white dark:bg-white/5 transition-colors duration-150 peer-checked:bg-royalblue-500 peer-checked:border-royalblue-500 peer-focus-visible:ring-2 peer-focus-visible:ring-royalblue-500/50 peer-focus-visible:ring-offset-1"
      />
      <svg
        class="absolute w-3 h-3 text-white opacity-0 peer-checked:opacity-100 transition-opacity duration-150 pointer-events-none"
        viewBox="0 0 12 12"
        fill="none"
      >
        <path d="M2 6.5L4.5 9L10 3" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" />
      </svg>
    </span>
    {{ label }}
  </label>
</template>

<style scoped></style>