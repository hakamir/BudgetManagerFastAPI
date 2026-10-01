<script setup lang="ts">
import BaseModal from "@components/modal/BaseModal.vue";
import type {SharingGroupOut} from "@api/sharing.ts";
import {TriangleAlert} from "@lucide/vue";
import TextInput from "@components/inputs/TextInput.vue";
import {ref} from "vue";

const props = defineProps<{
  modelValue: boolean
  group: SharingGroupOut
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'delete': [groupId: string]
}>()

const confirmationText = ref('')

const close = () => {
  emit('update:modelValue', false)
}


const onDelete = () => {
  confirmationText.value = ''
  emit('delete', props.group.public_id)
  close()
}
</script>

<template>
  <BaseModal
      :model-value="modelValue"
      @update:model-value="(v) => emit('update:modelValue', v)"
      title="Delete sharing group"
      max-width="max-w-2xl"
  >
    <div class="flex flex-col gap-3">
      <div class="flex items-start gap-3 rounded-xl border border-red-200 dark:border-red-900/40
                    bg-red-50 dark:bg-red-900/10 p-4">
        <TriangleAlert class-name="text-red-500 shrink-0 mt-0.5"/>
        <p class="text-sm text-red-700 dark:text-red-300">
          This action cannot be reversed. The sharing group will be permanently deleted.
        </p>
      </div>
      <div class="flex flex-col md:flex-row items-center gap-3">
      <span class="text-xs text-zinc-700 dark:text-zinc-300 select-none">
          Please enter the following text to confirm deletion:
      </span>
        <span class="p-2 text-sm text-zinc-700 dark:text-zinc-200 bg-zinc-400 border border-zinc-200 dark:border-zinc-700 dark:bg-zinc-800/70 rounded-lg">
          {{ props.group.public_id }}
      </span>
      </div>
      <TextInput
        v-model="confirmationText"
        class="w-full"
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
              @click="onDelete"
              :disabled="confirmationText !== props.group.public_id"
              class="text-sm font-medium px-4 py-2 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900
                   disabled:opacity-30 disabled:cursor-not-allowed! hover:opacity-90 transition"
          >
            Delete
          </button>
        </div>
      </div>
    </template>
  </BaseModal>
</template>