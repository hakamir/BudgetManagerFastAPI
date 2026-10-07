<script setup lang="ts">
import BaseModal from "@components/modal/BaseModal.vue";
import type {SharingGroupOut} from "@api/sharing.ts";
import TextInput from "@components/inputs/TextInput.vue";
import {TriangleAlert} from "@lucide/vue";
import {ref} from "vue";

const props = defineProps<{
  modelValue: boolean
  group: SharingGroupOut
  errorMessage?: string
  isSubmitting?: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'submit': [groupId: string, memberEmail: string]
}>()

const memberEmail = ref('')
const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

const close = () => {
  emit('update:modelValue', false)
}


const onConfirm = () => {
  emit('submit', props.group.public_id, memberEmail.value.trim())
}
</script>

<template>
  <BaseModal
      :model-value="modelValue"
      @update:model-value="(v) => emit('update:modelValue', v)"
      title="Invite new member"
      max-width="max-w-2xl"
  >
    <div class="flex flex-col gap-3">
      <div class="flex flex-col md:flex-row items-center gap-3">
        <TextInput v-model="memberEmail" label="New member email" class="w-full"/>
      </div>
      <div v-if="errorMessage"
           class="rounded-lg border border-yellow-200 bg-yellow-50 p-3 text-sm text-yellow-700 flex items-center gap-2
           dark:border-yellow-900/40 dark:bg-yellow-900/10 dark:text-yellow-300">
        <TriangleAlert/>
        {{ errorMessage }}
      </div>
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
              @click="onConfirm"
              :disabled="!emailRegex.test(memberEmail.trim())"
              class="text-sm font-medium px-4 py-2 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900
                   disabled:opacity-30 disabled:cursor-not-allowed! hover:opacity-90 transition"
          >
            Invite
          </button>
        </div>
      </div>
    </template>
  </BaseModal>
</template>