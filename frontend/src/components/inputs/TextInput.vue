<script setup lang="ts">
const model = defineModel<string>({default: ''})

const props = withDefaults(defineProps<{
  label?: string,
  disabled?: boolean
}>(), {
  label: '',
})
</script>

<template>
  <input
      v-model="model"
      type="text"
      :placeholder="label"
      class="flex-1 min-w-0 rounded-lg border border-zinc-200 dark:border-white/10 bg-white
                   dark:bg-white/5 px-2.5 py-1.5 text-sm text-zinc-900 dark:text-white
                   placeholder:text-zinc-400 disabled:opacity-50 disabled:cursor-not-allowed"
      :disabled="disabled"
  />
</template>