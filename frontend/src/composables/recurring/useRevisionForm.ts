import {ref, computed, watch} from 'vue'
import type {RecurringRevision, RecurringRevisionCreate, RecurringRevisionCorrect} from '@api/recurring.ts'

export function useRevisionForm(revision: () => RecurringRevision | undefined, minDate: () => string | undefined) {
  const amount = ref<number | null>(null)
  const effectiveFrom = ref<string>('')
  const generatePreviousTransactions = ref(false)

  const isEditing = computed(() => !!revision())

  watch(revision, (r) => {
    amount.value = r ? Number(r.amount) : null
    effectiveFrom.value = r ? r.effective_from : ''
    generatePreviousTransactions.value = false
  }, {immediate: true})

  const isValid = computed(() => {
    if (typeof amount.value !== 'number' || amount.value <= 0) return false
    if (!effectiveFrom.value) return false
    if (minDate() && effectiveFrom.value < (minDate() as string)) return false
    return true
  })

  const buildCreatePayload = (): RecurringRevisionCreate => ({
    amount: amount.value as number,
    effective_from: effectiveFrom.value,
    generate_previous_transactions: generatePreviousTransactions.value,
  })

  const buildCorrectPayload = (): RecurringRevisionCorrect => ({
    amount: amount.value as number,
    effective_from: effectiveFrom.value,
  })

  return {
    amount,
    effectiveFrom,
    generatePreviousTransactions,
    isEditing,
    isValid,
    buildCreatePayload,
    buildCorrectPayload
  }
}