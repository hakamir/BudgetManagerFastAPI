<script setup lang="ts">
import InputBase from './InputBase.vue'

const model = defineModel<string>({default: ''})

withDefaults(defineProps<{
  label?: string
  disabled?: boolean
  error?: boolean
  width?: string
}>(), {
  label: '',
  disabled: false,
  error: false,
  width: undefined,
})
</script>

<template>
  <InputBase :disabled="disabled" :error="error" :width="width">
    <input v-model="model"
           type="text"
           :placeholder="label"
           :disabled="disabled"
           class="w-full min-w-0 border-0 bg-transparent px-2.5 py-1.5 text-sm text-zinc-900 dark:text-white
           placeholder:text-zinc-400 outline-none focus:ring-0 disabled:cursor-not-allowed"
    />
  </InputBase>
</template>