import {ref, computed, watch} from 'vue'
import type {RecurrenceUnit, RecurringTransactionStructuralUpdate} from '@api/recurring.ts'
import {TransactionKind} from '@api/transaction.ts'
import type {RecurringTransactionView} from '@stores/recurring.ts'
import type {CategoryGroupsWithCategoriesByTransactionType} from '@api/category.ts'

type EntryType = 'expense' | 'income'
type TransactionSelector = 'expense/income' | 'transfer'
type EndCondition = 'never' | 'date' | 'occurrences'

export function useRecurringRuleForm(
  recurring: () => RecurringTransactionView | undefined,
  categories: () => CategoryGroupsWithCategoriesByTransactionType,
) {
  const selectedTransactionType = ref<TransactionSelector>('expense/income')
  const entryType = ref<EntryType>('expense')

  const form = ref({
    label: '',
    description: '',
    category_public_id: null as string | null,
    account_public_id: undefined as string | undefined,
    from_account_public_id: undefined as string | undefined,
    to_account_public_id: undefined as string | undefined,
    interval_unit: 'month' as RecurrenceUnit,
    interval_count: 1,
    anchor_to_month_end: false,
    generate_previous_transactions: false,
  })

  const endCondition = ref<EndCondition>('never')
  const endDate = ref<string>('')
  const maxOccurrences = ref<number | null>(null)

  const setEntryType = (type: EntryType) => {
    if (entryType.value === type) return
    entryType.value = type
    form.value.category_public_id = null
  }

  const groupsFor = computed(() =>
    entryType.value === 'expense' ? categories().expense : categories().income,
  )

  const splitTransferAccounts = (accounts: { public_id: string; amount: string }[]) => {
    const from = accounts.find((a) => Number(a.amount) < 0) ?? accounts[0]
    const to = accounts.find((a) => Number(a.amount) > 0) ?? accounts[1]
    return {from: from?.public_id, to: to?.public_id}
  }

  const resetFrom = (item: RecurringTransactionView) => {
    selectedTransactionType.value = item.kind === 'transfer' ? 'transfer' : 'expense/income'
    if (item.kind === 'income' || item.kind === 'expense') entryType.value = item.kind

    const transferAccounts = item.kind === 'transfer' ? splitTransferAccounts(item.accounts) : null

    form.value = {
      label: item.label,
      description: item.description ?? '',
      category_public_id: item.category?.public_id ?? null,
      account_public_id: item.kind !== 'transfer' ? item.accounts[0]?.public_id : undefined,
      from_account_public_id: transferAccounts?.from,
      to_account_public_id: transferAccounts?.to,
      interval_unit: item.interval_unit,
      interval_count: item.interval_count,
      anchor_to_month_end: item.anchor_to_month_end,
      generate_previous_transactions: false,
    }

    if (item.max_occurrences) {
      endCondition.value = 'occurrences'
      maxOccurrences.value = item.max_occurrences
    } else if (item.end_date) {
      endCondition.value = 'date'
      endDate.value = item.end_date
      maxOccurrences.value = null
    } else {
      endCondition.value = 'never'
      maxOccurrences.value = null
    }
  }

  watch(recurring, (item) => {
    if (item) resetFrom(item)
  }, {immediate: true})

  const isEndConditionValid = computed(() => {
    const item = recurring()
    if (endCondition.value === 'date') {
      if (!item || !endDate.value) return false
      return endDate.value >= item.start_date
    }
    if (endCondition.value === 'occurrences') {
      return typeof maxOccurrences.value === 'number' && maxOccurrences.value > 0
    }
    return true
  })

  const isValid = computed(() => {
    if (!form.value.label.trim()) return false
    if (!form.value.interval_count || form.value.interval_count <= 0) return false
    if (!isEndConditionValid.value) return false

    if (selectedTransactionType.value === 'transfer') {
      return !!form.value.from_account_public_id
        && !!form.value.to_account_public_id
        && form.value.from_account_public_id !== form.value.to_account_public_id
    }
    return !!form.value.account_public_id && !!form.value.category_public_id
  })

  const buildPayload = (): RecurringTransactionStructuralUpdate => {
    const base = {
      label: form.value.label.trim(),
      description: form.value.description.trim() || null,
      interval_unit: form.value.interval_unit,
      interval_count: form.value.interval_count,
      anchor_to_month_end: form.value.interval_unit === 'month' ? form.value.anchor_to_month_end : false,
      end_date: endCondition.value === 'date' ? endDate.value : null,
      max_occurrences: endCondition.value === 'occurrences' ? maxOccurrences.value : null,
      generate_previous_transactions: form.value.generate_previous_transactions,
    }

    if (selectedTransactionType.value === 'transfer') {
      return {
        ...base,
        kind: TransactionKind.TRANSFER,
        from_account_public_id: form.value.from_account_public_id as string,
        to_account_public_id: form.value.to_account_public_id as string,
      }
    }
    return {
      ...base,
      kind: entryType.value === 'expense' ? TransactionKind.EXPENSE : TransactionKind.INCOME,
      account_public_id: form.value.account_public_id as string,
      category_public_id: form.value.category_public_id as string,
    }
  }

  return {
    selectedTransactionType, entryType, setEntryType, groupsFor,
    form, endCondition, endDate, maxOccurrences,
    isValid, buildPayload,
  }
}