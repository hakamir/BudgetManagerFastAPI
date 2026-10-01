<script setup lang="ts">
import BaseModal from "@components/modal/BaseModal.vue";
import {computed, ref} from "vue";
import type {SharingGroupWrite} from "@api/sharing.ts";
import TextInput from "@components/inputs/TextInput.vue";

const props = defineProps<{
  modelValue: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  submit: [payload: SharingGroupWrite]
}>()

const close = () => {
  emit('update:modelValue', false)
}

const name = ref('')
const currency = ref('EUR')

const isValid = computed(() =>
    name.value.trim() !== ''
)

const submit = () => {
  if (!isValid.value) return

  let payload: SharingGroupWrite

  payload = {
    name: name.value,
    currency: currency.value
  }

  name.value = ''
  currency.value = 'EUR'
  emit('submit', payload)
  close()
}
</script>

<template>
  <BaseModal
      :model-value="modelValue"
      @update:model-value="(v) => emit('update:modelValue', v)"
      title="New sharing group"
      max-width="max-w-2xl"
  >
    <div>
      <TextInput
          v-model="name"
          label="Name"
          placeholder="Enter name"
          :error="!isValid"
      />
    </div>
    <template #footer>
      <div class="flex items-center justify-between gap-3">
        <div class="text-xs text-zinc-500 dark:text-zinc-400">
        </div>
        <div class="flex items-center gap-2">
          <button
              type="button"
              @click="close"
              class="text-sm px-4 py-2 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition"
          >
            Cancel
          </button>
          <button
              type="button"
              :disabled="!isValid"
              @click="submit"
              class="text-sm font-medium px-4 py-2 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900
                   disabled:opacity-30 disabled:cursor-not-allowed hover:opacity-90 transition"
          >
            Create group
          </button>
        </div>
      </div>
    </template>
  </BaseModal>
</template>