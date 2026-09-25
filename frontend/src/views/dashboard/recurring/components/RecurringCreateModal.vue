<script setup lang="ts">
import {ref, computed, onMounted, watch} from 'vue'
import type {CategoryGroupsWithCategoriesByTransactionType} from '@api/category.ts'
import {TransactionKind} from '@api/transaction.ts'
import type {
  RecurrenceUnit,
  RecurringEntryWrite,
  RecurringTransferWrite,
  RecurringTransactionCreate,
} from '@api/recurring.ts'
import {useAccountStore} from '@stores/account.ts'
import BaseModal from '@components/BaseModal.vue'
import CategoryPicker from '@components/CategoryPicker.vue'
import LucideDynamicIcon from "@components/LucideDynamicIcon.vue";
import DayCalendar from "@components/calendar/DayCalendar.vue";
import AppSelect, {type SelectOption} from "@components/AppSelect.vue";
import NumberInput from "@components/inputs/NumberInput.vue";
import SlidingTabs, {type SlidingTabItem} from "@components/SlidingTabs.vue";

type TransactionType = 'expense' | 'income'
type TransactionSelector = 'expense/income' | 'transfer'
type EndCondition = 'never' | 'date' | 'occurrences'

const props = defineProps<{
  modelValue: boolean
  categories: CategoryGroupsWithCategoriesByTransactionType
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  submit: [payload: RecurringTransactionCreate]
}>()

// --- account --------------------------------

const accountStore = useAccountStore()

onMounted(() => {
  if (accountStore.accounts.length === 0) {
    accountStore.fetchUserAccounts()
  }
})

const accountOptions = computed<SelectOption[]>(() =>
    accountStore.accounts.map((a) => ({
      value: a.public_id,
      label: a.label,
    })),
)

const accountCurrency = (accountId: string | null): string => {
  return accountStore.accounts.find((a) => a.public_id === accountId)?.currency ?? 'EUR'
}

const todayLocal = (): string => {
  const d = new Date()
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

// --- transaction type / kind --------------------------------

const transactionType: SlidingTabItem<TransactionSelector>[] = [
  {label: 'Expense/income', id: 'expense/income'},
  {label: 'Transfer', id: 'transfer'},
]

const selectedTransactionType = ref<TransactionSelector>('expense/income')
const entryType = ref<TransactionType>('expense')

const setEntryType = (type: TransactionType) => {
  if (entryType.value === type) return
  entryType.value = type
  categoryPublicId.value = null
}

const groupsFor = computed(() =>
    entryType.value === 'expense' ? props.categories.expense : props.categories.income,
)

// --- shared form state --------------------------------

const accountPublicId = ref<string | undefined>(undefined)
const categoryPublicId = ref<string | null>(null)
const fromAccountPublicId = ref<string | undefined>(undefined)
const toAccountPublicId = ref<string | undefined>(undefined)

const label = ref('')
const description = ref('')
const amount = ref<number | null>(null)

watch(
    () => accountStore.accounts,
    (accounts) => {
      if (accounts.length === 0) return
      if (!accountPublicId.value) accountPublicId.value = accounts[0].public_id
      if (!fromAccountPublicId.value) fromAccountPublicId.value = accounts[0].public_id
    },
    {immediate: true},
)

const currentCurrency = computed(() =>
    selectedTransactionType.value === 'transfer'
        ? accountCurrency(fromAccountPublicId.value ?? null)
        : accountCurrency(accountPublicId.value ?? null),
)

const toAccountOptions = computed(() =>
    accountOptions.value.filter((o) => o.value !== fromAccountPublicId.value),
)

// --- recurrence settings --------------------------------

const intervalUnitOptions: SelectOption[] = [
  {value: 'day', label: 'Day(s)'},
  {value: 'week', label: 'Week(s)'},
  {value: 'month', label: 'Month(s)'},
  {value: 'year', label: 'Year(s)'},
]

const intervalUnit = ref<RecurrenceUnit>('month')
const intervalCount = ref<number>(1)
const anchorToMonthEnd = ref(false)

const startDate = ref<string>(todayLocal())

const endCondition = ref<EndCondition>('never')
const endDate = ref<string>(todayLocal())
const maxOccurrences = ref<number | null>(null)

const generatePreviousTransactions = ref(false)

// --- validation ---------------------------------------------------

const isEntryValid = computed(() => {
  if (!accountPublicId.value || !categoryPublicId.value) return false
  return true
})

const isTransferValid = computed(() => {
  if (!fromAccountPublicId.value || !toAccountPublicId.value) return false
  return fromAccountPublicId.value !== toAccountPublicId.value
})

const isEndConditionValid = computed(() => {
  if (endCondition.value === 'date') return !!endDate.value && endDate.value >= startDate.value
  if (endCondition.value === 'occurrences') return typeof maxOccurrences.value === 'number' && maxOccurrences.value > 0
  return true
})

const isValid = computed(() => {
  if (!label.value.trim()) return false
  if (typeof amount.value !== 'number' || amount.value <= 0) return false
  if (!startDate.value) return false
  if (!intervalCount.value || intervalCount.value <= 0) return false
  if (!isEndConditionValid.value) return false

  return selectedTransactionType.value === 'transfer' ? isTransferValid.value : isEntryValid.value
})

// --- reset / submit --------------------------------

const close = () => {
  emit('update:modelValue', false)
}

const resetForm = () => {
  selectedTransactionType.value = 'expense/income'
  entryType.value = 'expense'
  categoryPublicId.value = null
  toAccountPublicId.value = undefined
  label.value = ''
  description.value = ''
  amount.value = null
  intervalUnit.value = 'month'
  intervalCount.value = 1
  anchorToMonthEnd.value = false
  startDate.value = todayLocal()
  endCondition.value = 'never'
  endDate.value = todayLocal()
  maxOccurrences.value = null
  generatePreviousTransactions.value = false
}

const submit = () => {
  if (!isValid.value) return

  const base = {
    amount: amount.value as number,
    label: label.value.trim(),
    description: description.value.trim() || null,
    interval_unit: intervalUnit.value,
    interval_count: intervalCount.value,
    anchor_to_month_end: intervalUnit.value === 'month' ? anchorToMonthEnd.value : false,
    start_date: startDate.value,
    end_date: endCondition.value === 'date' ? endDate.value : null,
    max_occurrences: endCondition.value === 'occurrences' ? maxOccurrences.value : null,
    generate_previous_transactions: generatePreviousTransactions.value,
  }

  let payload: RecurringTransactionCreate

  if (selectedTransactionType.value === 'transfer') {
    payload = {
      ...base,
      kind: TransactionKind.TRANSFER,
      currency: accountCurrency(fromAccountPublicId.value ?? null),
      from_account_public_id: fromAccountPublicId.value as string,
      to_account_public_id: toAccountPublicId.value as string,
    } satisfies RecurringTransferWrite
  } else {
    payload = {
      ...base,
      kind: entryType.value === 'expense' ? TransactionKind.EXPENSE : TransactionKind.INCOME,
      currency: accountCurrency(accountPublicId.value ?? null),
      account_public_id: accountPublicId.value as string,
      category_public_id: categoryPublicId.value as string,
    } satisfies RecurringEntryWrite
  }

  emit('submit', payload)
  resetForm()
  close()
}
</script>

<template>
  <BaseModal
      :model-value="modelValue"
      @update:model-value="(v) => emit('update:modelValue', v)"
      title="New recurring transaction"
      max-width="max-w-2xl"
  >
    <div class="flex flex-col gap-4" @keydown.ctrl.enter.prevent="submit" @keydown.meta.enter.prevent="submit">
      <div class="flex justify-end">
        <SlidingTabs :items="transactionType" v-model="selectedTransactionType"></SlidingTabs>
      </div>

      <!-- ============ EXPENSE / INCOME ============ -->
      <template v-if="selectedTransactionType === 'expense/income'">
        <AppSelect
            v-model="accountPublicId as string"
            :options="accountOptions"
            placeholder="Choose account"
        />

        <div class="flex items-center gap-2 flex-wrap">
          <div class="inline-flex rounded-full bg-zinc-100 dark:bg-white/5 p-0.5 shrink-0">
            <button
                type="button"
                @click="setEntryType('expense')"
                class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                :class="
                entryType === 'expense'
                  ? 'bg-white dark:bg-zinc-800 text-orange-600 dark:text-orange-400 shadow-sm'
                  : 'text-zinc-500 dark:text-zinc-400'
              "
            >
              Expense
            </button>
            <button
                type="button"
                @click="setEntryType('income')"
                class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                :class="
                entryType === 'income'
                  ? 'bg-white dark:bg-zinc-800 text-emerald-600 dark:text-emerald-400 shadow-sm'
                  : 'text-zinc-500 dark:text-zinc-400'
              "
            >
              Income
            </button>
          </div>

          <CategoryPicker
              v-model="categoryPublicId"
              :groups="groupsFor"
              :accent="entryType"
              placeholder="Choose category"
          />
        </div>
      </template>

      <!-- ============ TRANSFER ============ -->
      <template v-else>
        <div class="flex items-center gap-2">
          <AppSelect
              v-model="fromAccountPublicId as string"
              :options="accountOptions"
              placeholder="From account"
              class="flex-1 min-w-0"
          />
          <LucideDynamicIcon name="arrow-right" :size="14" class="text-zinc-400 shrink-0"/>
          <AppSelect
              v-model="toAccountPublicId as string"
              :options="toAccountOptions"
              placeholder="To account"
              class="flex-1 min-w-0"
          />
        </div>
      </template>

      <!-- ============ LABEL / AMOUNT / DESCRIPTION ============ -->
      <div class="flex items-center gap-2">
        <input
            v-model="label"
            type="text"
            placeholder="Label"
            class="flex-1 min-w-0 rounded-lg border border-zinc-200 dark:border-white/10 bg-white
                 dark:bg-white/5 px-2.5 py-1.5 text-sm text-zinc-900 dark:text-white
                 placeholder:text-zinc-400"
        />
        <NumberInput
            v-model.number="amount"
            :min="0"
            width="9rem"
            :currency="currentCurrency"
        />
      </div>
      <input
          v-model="description"
          type="text"
          placeholder="Description"
          class="flex-1 min-w-0 rounded-lg border border-zinc-200 dark:border-white/10 bg-white
               dark:bg-white/5 px-2.5 py-1.5 text-sm text-zinc-900 dark:text-white
               placeholder:text-zinc-400"
      >

      <!-- ============ RECURRENCE ============ -->
      <div class="flex flex-col gap-3 p-3 rounded-xl border border-zinc-100 dark:border-white/5
                bg-zinc-50/50 dark:bg-white/2">
        <div class="flex items-center gap-2 flex-wrap">
          <span class="text-xs font-medium text-zinc-500 dark:text-zinc-400">Every</span>
          <input
              v-model.number="intervalCount"
              type="number"
              min="1"
              class="w-16 rounded-lg border border-zinc-200 dark:border-white/10 bg-white
                   dark:bg-white/5 px-2 py-1.5 text-sm text-zinc-900 dark:text-white text-center"
          />
          <AppSelect
              v-model="intervalUnit as string"
              :options="intervalUnitOptions"
              class="w-36"
          />

          <label
              v-if="intervalUnit === 'month'"
              class="flex items-center gap-1.5 text-xs text-zinc-500 dark:text-zinc-400 ml-2 cursor-pointer"
          >
            <input type="checkbox" v-model="anchorToMonthEnd" class="rounded border-zinc-300 dark:border-white/20"/>
            Anchor to end of month
          </label>
        </div>

        <div class="flex items-center gap-2">
          <span class="text-xs font-medium text-zinc-500 dark:text-zinc-400 w-14 shrink-0">Starts</span>
          <DayCalendar v-model:booked-from="startDate" v-model:booked-to="startDate"/>
        </div>

        <div class="flex flex-col gap-2">
          <span class="text-xs font-medium text-zinc-500 dark:text-zinc-400">Ends</span>
          <div class="flex items-center gap-2 flex-wrap">
            <div class="inline-flex rounded-full bg-zinc-100 dark:bg-white/5 p-0.5 shrink-0">
              <button
                  type="button"
                  @click="endCondition = 'never'"
                  class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                  :class="endCondition === 'never'
                    ? 'bg-white dark:bg-zinc-800 text-zinc-900 dark:text-white shadow-sm'
                    : 'text-zinc-500 dark:text-zinc-400'"
              >
                Never
              </button>
              <button
                  type="button"
                  @click="endCondition = 'date'"
                  class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                  :class="endCondition === 'date'
                    ? 'bg-white dark:bg-zinc-800 text-zinc-900 dark:text-white shadow-sm'
                    : 'text-zinc-500 dark:text-zinc-400'"
              >
                On date
              </button>
              <button
                  type="button"
                  @click="endCondition = 'occurrences'"
                  class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                  :class="endCondition === 'occurrences'
                    ? 'bg-white dark:bg-zinc-800 text-zinc-900 dark:text-white shadow-sm'
                    : 'text-zinc-500 dark:text-zinc-400'"
              >
                After N times
              </button>
            </div>

            <DayCalendar
                v-if="endCondition === 'date'"
                v-model:booked-from="endDate"
                v-model:booked-to="endDate"
            />

            <input
                v-if="endCondition === 'occurrences'"
                v-model.number="maxOccurrences"
                type="number"
                min="1"
                placeholder="Occurrences"
                class="w-28 rounded-lg border border-zinc-200 dark:border-white/10 bg-white
                     dark:bg-white/5 px-2 py-1.5 text-sm text-zinc-900 dark:text-white"
            />
          </div>
        </div>

        <label class="flex items-center gap-1.5 text-xs text-zinc-500 dark:text-zinc-400 cursor-pointer">
          <input type="checkbox" v-model="generatePreviousTransactions"
                 class="rounded border-zinc-300 dark:border-white/20"/>
          Generate occurrences already due since the start date
        </label>
      </div>
    </div>

    <template #footer>
      <div class="flex items-center justify-end gap-2">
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
          Create
        </button>
      </div>
    </template>
  </BaseModal>
</template>