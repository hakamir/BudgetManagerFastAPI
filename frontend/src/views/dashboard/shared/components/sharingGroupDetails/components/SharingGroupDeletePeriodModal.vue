<script setup lang="ts">
import BaseModal from "@components/modal/BaseModal.vue";
import type {SharingPeriodOut} from "@api/sharing.ts";
import {CircleQuestionMark} from "@lucide/vue";

const props = defineProps<{
  modelValue: boolean
  period: SharingPeriodOut
  formatPeriod: (period: SharingPeriodOut) => string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'delete': [period: SharingPeriodOut]
}>()

const close = () => {
  emit('update:modelValue', false)
}


const onDelete = () => {
  emit('delete', props.period)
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
      <div class="flex items-center gap-3 rounded-xl border border-blue-200 dark:border-blue-900/40
                    bg-blue-50 dark:bg-blue-900/10 p-4">
        <CircleQuestionMark class="text-blue-500 shrink-0 mt-0.5"/>
        <p class="text-sm text-blue-700 dark:text-blue-300">
          Your about to delete the period "{{ formatPeriod(period) }}".
        </p>
      </div>
      <p class="text-xs text-zinc-700 dark:text-zinc-400">
        The period will only be removed from the sharing group. All added transactions will remain stored.
      </p>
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