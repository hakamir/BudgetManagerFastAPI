<script setup lang="ts">
import {ref} from 'vue'
import {Eye, EyeOff} from '@lucide/vue'
import InputBase from './InputBase.vue'

const model = defineModel<string>({default: ''})

const props = withDefaults(defineProps<{
  label?: string
  disabled?: boolean
  error?: boolean
  width?: string
  type?: string
}>(), {
  label: '',
  disabled: false,
  error: false,
  width: undefined,
  type: 'text'
})

const showPassword = ref(false)
</script>

<template>
  <InputBase :disabled="disabled" :error="error" :width="width">
    <input v-model="model"
           :type="type === 'password' && showPassword ? 'text' : type"
           :placeholder="label"
           :disabled="disabled"
           class="w-full min-w-0 border-0 bg-transparent px-2.5 py-1.5 text-sm text-zinc-900 dark:text-white
           placeholder:text-zinc-400 outline-none focus:ring-0 disabled:cursor-not-allowed"
    />

    <button
        v-if="type === 'password'"
        type="button"
        :disabled="disabled"
        :aria-label="showPassword ? 'Masquer le mot de passe' : 'Afficher le mot de passe'"
        class="mr-2 flex shrink-0 items-center justify-center text-zinc-400 hover:text-zinc-600 disabled:cursor-not-allowed dark:hover:text-zinc-200"
        @click="showPassword = !showPassword"
    >
      <EyeOff v-if="showPassword" :size="18"/>
      <Eye v-else :size="18"/>
    </button>
  </InputBase>
</template>

<style scoped>
input:autofill,
input:-webkit-autofill {
  border: none;
  border-radius: 0.5rem;
  margin-inline: 0 12px;
}
</style>