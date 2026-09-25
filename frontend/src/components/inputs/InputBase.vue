<script setup lang="ts">
withDefaults(defineProps<{
  disabled?: boolean
  error?: boolean
  width?: string
}>(), {
  disabled: false,
  error: false,
  width: undefined
})
</script>

<template>
  <div
      class="inline-flex items-center rounded-lg border border-zinc-200 dark:border-white/10 bg-white dark:bg-white/5 text-sm text-zinc-900 dark:text-white transition-colors"
      :class="[error ? 'border-red-500/50 bg-red-800/10': 'focus-within:border-zinc-400 dark:focus-within:border-white/20',
      disabled ? 'opacity-50 cursor-not-allowed' : '',
    ]"
      :style="{ width }"
  >
    <slot/>
  </div>
</template>