<script setup lang="ts">
import type {RecurringRevision} from '@api/recurring.ts'
import DayCalendar from '@components/calendar/DayCalendar.vue'
import NumberInput from '@components/inputs/NumberInput.vue'
import {useRevisionForm} from '@composables/recurring/useRevisionForm.ts'

const props = defineProps<{
  revision: RecurringRevision | undefined  // undefined = create
  currency: string
  minDate: string | undefined
  isSaving: boolean
}>()

const emit = defineEmits<{
  cancel: []
  saveCreate: [payload: ReturnType<typeof form.buildCreatePayload>]
  saveCorrect: [payload: ReturnType<typeof form.buildCorrectPayload>]
}>()

const form = useRevisionForm(() => props.revision, () => props.minDate)

const submit = () => {
  if (!form.isValid.value) return
  if (form.isEditing.value) {
    emit('saveCorrect', form.buildCorrectPayload())
  } else {
    emit('saveCreate', form.buildCreatePayload())
  }
}
</script>

<template>
  <div
      class="flex flex-col gap-3 p-3 rounded-xl border border-zinc-100 dark:border-white/5 bg-zinc-50/50 dark:bg-white/2">
    <span class="text-xs font-medium text-zinc-500 dark:text-zinc-400">
      {{ form.isEditing.value ? 'Edit revision' : 'New revision' }}
    </span>

    <div class="flex items-center gap-2">
      <NumberInput v-model.number="form.amount.value" :min="0" :currency="currency"/>
      <DayCalendar
          v-model:booked-from="form.effectiveFrom.value"
          v-model:booked-to="form.effectiveFrom.value"
          width="8rem"
      />
    </div>

    <label
        v-if="!form.isEditing.value"
        class="flex items-center gap-1.5 text-xs text-zinc-500 dark:text-zinc-400 cursor-pointer"
    >
      <input type="checkbox" v-model="form.generatePreviousTransactions.value"
             class="rounded border-zinc-300 dark:border-white/20"/>
      Generate transactions already due since this date
    </label>

    <div class="flex items-center justify-end gap-2">
      <button type="button" @click="emit('cancel')"
              class="text-sm px-3 py-1.5 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition">
        Cancel
      </button>
      <button
          type="button"
          :disabled="!form.isValid.value || isSaving"
          @click="submit"
          class="text-sm font-medium px-3 py-1.5 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900
               disabled:opacity-30 disabled:cursor-not-allowed hover:opacity-90 transition"
      >
        Save
      </button>
    </div>
  </div>
</template>