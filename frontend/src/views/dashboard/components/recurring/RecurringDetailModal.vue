<script setup lang="ts">
import {ref, computed, watch, onMounted} from 'vue'
import type {CategoryGroupsWithCategoriesByTransactionType} from '@api/category.ts'
import {TransactionKind} from '@api/transaction.ts'
import type {
  RecurrenceUnit,
  RecurringEntryWrite,
  RecurringTransferWrite,
  RecurringTransactionUpdate, RecurringRevision,
} from '@api/recurring.ts'
import type {RecurringTransactionView} from '@stores/recurring.ts'
import {useAccountStore} from '@stores/account.ts'
import BaseModal from '@components/BaseModal.vue'
import CategoryPicker from '@components/CategoryPicker.vue'
import AppSelect from '@components/AppSelect.vue'
import type {SelectOption} from '@components/AppSelect.vue'
import LucideDynamicIcon from '@components/LucideDynamicIcon.vue'
import DayCalendar from "@components/calendar/DayCalendar.vue";
import NumberInput from "@components/inputs/NumberInput.vue";
import TextInput from "@components/inputs/TextInput.vue";
import {getLocale} from "@utils/locale.ts";

type EntryType = 'expense' | 'income'
type TransactionSelector = 'expense/income' | 'transfer'
type EndCondition = 'never' | 'date' | 'occurrences'
type ViewMode = 'view' | 'edit' | 'confirm-delete'

const props = defineProps<{
  modelValue: boolean
  recurring: RecurringTransactionView | undefined
  revisions: RecurringRevision[]
  categories: CategoryGroupsWithCategoriesByTransactionType
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  update: [publicId: string, payload: RecurringTransactionUpdate]
  delete: [publicId: string]
}>()

const mode = ref<ViewMode>('view')

watch(
    () => props.recurring?.public_id,
    () => (mode.value = 'view'),
)

// --- accounts (nécessaires au payload complet, cf. RecurringTransactionUpdate) ---

const accountStore = useAccountStore()

onMounted(() => {
  if (accountStore.accounts.length === 0) {
    accountStore.fetchUserAccounts()
  }
})

const accountOptions = computed<SelectOption[]>(() =>
    accountStore.accounts.map((a) => ({value: a.public_id, label: a.label})),
)

const accountCurrency = (accountId: string | null | undefined): string => {
  return accountStore.accounts.find((a) => a.public_id === accountId)?.currency ?? 'EUR'
}

// --- transaction type / kind --------------------------------

const selectedTransactionType = ref<TransactionSelector>('expense/income')
const entryType = ref<EntryType>('expense')

const setEntryType = (type: EntryType) => {
  if (entryType.value === type) return
  entryType.value = type
  form.value.category_public_id = null
}

const groupsFor = computed(() =>
    entryType.value === 'expense' ? props.categories.expense : props.categories.income,
)

// --- edit form state -----------------------------------------------------

const form = ref({
  label: '',
  description: '',
  amount: null as number | null,
  category_public_id: null as string | null,
  account_public_id: undefined as string | undefined,
  from_account_public_id: undefined as string | undefined,
  to_account_public_id: undefined as string | undefined,
  interval_unit: 'month' as RecurrenceUnit,
  interval_count: 1,
  anchor_to_month_end: false,
  start_date: '',
  new_revision: false,
  revision_effective_from: '',
  generate_previous_transactions: false,
})

const endCondition = ref<EndCondition>('never')
const endDate = ref<string>('')
const maxOccurrences = ref<number | null>(null)

// Un transfert récurrent a deux postings compte (from = montant négatif,
// to = montant positif) ; on les retrouve depuis le tableau mappé par le store.
const splitTransferAccounts = (accounts: { public_id: string; amount: string }[]) => {
  const from = accounts.find((a) => Number(a.amount) < 0) ?? accounts[0]
  const to = accounts.find((a) => Number(a.amount) > 0) ?? accounts[1]
  return {from: from?.public_id, to: to?.public_id}
}

// Le formulaire (et les pickers compte/catégorie) se réinitialise sur la
// transaction récurrente affichée à chaque ouverture.
watch(
    () => props.recurring,
    (item) => {
      if (!item) return

      selectedTransactionType.value = item.kind === 'transfer' ? 'transfer' : 'expense/income'
      if (item.kind === 'income' || item.kind === 'expense') entryType.value = item.kind

      const transferAccounts = item.kind === 'transfer' ? splitTransferAccounts(item.accounts) : null

      const amount = item.kind === 'transfer'
          ? Math.abs(Number(
              item.accounts.find((a) => Number(a.amount) < 0)?.amount ?? item.accounts[0]?.amount ?? 0,
          ))
          : Math.abs(Number(item.category?.amount ?? item.accounts[0]?.amount ?? 0))

      form.value = {
        label: item.label,
        description: item.description ?? '',
        amount,
        category_public_id: item.category?.public_id ?? null,
        account_public_id: item.kind !== 'transfer' ? item.accounts[0]?.public_id : undefined,
        from_account_public_id: transferAccounts?.from,
        to_account_public_id: transferAccounts?.to,
        interval_unit: item.interval_unit,
        interval_count: item.interval_count,
        anchor_to_month_end: item.anchor_to_month_end,
        start_date: item.start_date,
        generate_previous_transactions: false,
        new_revision: false,
        revision_effective_from: new Date().toISOString().split('T')[0],
      }

      if (item.max_occurrences) {
        endCondition.value = 'occurrences'
        maxOccurrences.value = item.max_occurrences
        endDate.value = item.start_date
      } else if (item.end_date) {
        endCondition.value = 'date'
        endDate.value = item.end_date
        maxOccurrences.value = null
      } else {
        endCondition.value = 'never'
        endDate.value = item.start_date
        maxOccurrences.value = null
      }
    },
    {immediate: true},
)

const intervalUnitOptions: SelectOption[] = [
  {value: 'day', label: 'Day(s)'},
  {value: 'week', label: 'Week(s)'},
  {value: 'month', label: 'Month(s)'},
  {value: 'year', label: 'Year(s)'},
]

const toAccountOptions = computed(() =>
    accountOptions.value.filter((o) => o.value !== form.value.from_account_public_id),
)

const currentCurrency = computed(() =>
    selectedTransactionType.value === 'transfer'
        ? accountCurrency(form.value.from_account_public_id)
        : accountCurrency(form.value.account_public_id),
)

// --- validation ---------------------------------------------------

const isEndConditionValid = computed(() => {
  if (endCondition.value === 'date') return !!endDate.value && endDate.value >= form.value.start_date
  if (endCondition.value === 'occurrences') return typeof maxOccurrences.value === 'number' && maxOccurrences.value > 0
  return true
})

const isValid = computed(() => {
  if (!form.value.label.trim()) return false
  if (typeof form.value.amount !== 'number' || form.value.amount <= 0) return false
  if (!form.value.start_date) return false
  if (!form.value.interval_count || form.value.interval_count <= 0) return false
  if (!isEndConditionValid.value) return false

  if (selectedTransactionType.value === 'transfer') {
    return !!form.value.from_account_public_id
        && !!form.value.to_account_public_id
        && form.value.from_account_public_id !== form.value.to_account_public_id
  }

  return !!form.value.account_public_id && !!form.value.category_public_id
})

// --- actions ---------------------------------------------------

const startEdit = () => {
  mode.value = 'edit'
}

const cancelEdit = () => {
  mode.value = 'view'
}

const saveEdit = () => {
  if (!isValid.value || !props.recurring) return

  const base = {
    amount: form.value.amount as number,
    label: form.value.label.trim(),
    description: form.value.description.trim() || null,
    interval_unit: form.value.interval_unit,
    interval_count: form.value.interval_count,
    anchor_to_month_end: form.value.interval_unit === 'month' ? form.value.anchor_to_month_end : false,
    start_date: form.value.start_date,
    end_date: endCondition.value === 'date' ? endDate.value : null,
    max_occurrences: endCondition.value === 'occurrences' ? maxOccurrences.value : null,
    generate_previous_transactions: form.value.generate_previous_transactions,
  }

  let payload: RecurringTransactionUpdate

  // Remplacement complet (PUT = RecurringTransactionUpdate = RecurringTransactionCreate) :
  // selon l'onglet actif, on ne peut produire qu'un payload entry OU transfer.
  if (selectedTransactionType.value === 'transfer') {
    payload = {
      ...base,
      kind: TransactionKind.TRANSFER,
      currency: accountCurrency(form.value.from_account_public_id),
      from_account_public_id: form.value.from_account_public_id as string,
      to_account_public_id: form.value.to_account_public_id as string,
      new_revision: form.value.new_revision,
      revision_effective_from: form.value.revision_effective_from,
    } satisfies RecurringTransferWrite
  } else {
    payload = {
      ...base,
      kind: entryType.value === 'expense' ? TransactionKind.EXPENSE : TransactionKind.INCOME,
      currency: accountCurrency(form.value.account_public_id),
      account_public_id: form.value.account_public_id as string,
      category_public_id: form.value.category_public_id as string,
      new_revision: form.value.new_revision,
      revision_effective_from: form.value.revision_effective_from,
    } satisfies RecurringEntryWrite
  }

  emit('update', props.recurring.public_id, payload)
  mode.value = 'view'
  close()
}

const confirmDelete = () => {
  if (!props.recurring) return
  emit('delete', props.recurring.public_id)
  close()
}

const close = () => {
  emit('update:modelValue', false)
  mode.value = 'view'
}

const title = computed(() => {
  if (mode.value === 'edit') return 'Modify recurring transaction'
  if (mode.value === 'confirm-delete') return 'Delete recurring transaction'
  return 'Recurring transaction details'
})

// --- view mode helpers ---------------------------------------------------

const formatInterval = (count: number, unit: RecurrenceUnit): string => {
  const units: Record<RecurrenceUnit, string> = {day: 'day', week: 'week', month: 'month', year: 'year'}
  return count === 1 ? `Every ${units[unit]}` : `Every ${count} ${units[unit]}s`
}

const formatDate = (date: string) =>
    new Date(date).toLocaleDateString('fr-FR', {day: 'numeric', month: 'long', year: 'numeric'})

const viewAmount = computed(() => {
  if (!props.recurring) return 0
  const item = props.recurring
  return item.kind === 'transfer'
      ? Math.abs(Number(item.accounts.find((a) => Number(a.amount) < 0)?.amount ?? item.accounts[0]?.amount ?? 0))
      : Math.abs(Number(item.category?.amount ?? item.accounts[0]?.amount ?? 0))
})

const isCurrentRevision = (index: number) => {
  const revision = props.revisions[index]
  const nextRevision = props.revisions[index + 1]

  const today = new Date().toISOString().slice(0, 10)

  if (today < revision.effective_from) {
    return false
  }

  if (!nextRevision) {
    return true
  }

  return today < nextRevision.effective_from
}

</script>

<template>
  <BaseModal
      :model-value="modelValue"
      @update:model-value="(v) => emit('update:modelValue', v)"
      :title="title"
      max-width="max-w-xl"
  >
    <template v-if="recurring">

      <!-- ============ VIEW MODE ============ -->
      <div v-if="mode === 'view'" class="flex flex-col gap-5">
        <div class="flex items-center gap-3">
          <div
              class="flex items-center justify-center w-11 h-11 rounded-xl shrink-0"
              :class="recurring.kind === 'income'
                ? 'bg-emerald-500/10 text-emerald-500'
                : recurring.kind === 'expense'
                  ? 'bg-orange-500/10 text-orange-700'
                  : 'bg-sky-500/10 text-sky-500'"
          >
            <LucideDynamicIcon
                :name="recurring.kind !== 'transfer' ? recurring.category?.icon?.src : 'arrow-right-left'"
                :size="20"
            />
          </div>
          <div class="flex flex-col min-w-0">
            <span class="text-base font-medium text-zinc-900 dark:text-white truncate">
              {{ recurring.label }}
            </span>
            <span class="text-xs text-zinc-500 dark:text-zinc-400">
              {{ recurring.kind !== 'transfer' ? recurring.category?.name : 'Transfer' }}
            </span>
          </div>
          <span
              class="ml-auto font-mono text-lg font-semibold tabular-nums shrink-0"
              :class="recurring.kind === 'income'
                ? 'text-emerald-500 dark:text-emerald-400'
                : 'text-zinc-900 dark:text-white'"
          >
            {{ recurring.kind === 'income' ? '+' : recurring.kind === 'expense' ? '-' : '' }}{{
              viewAmount.toLocaleString(getLocale(), {
                style: 'currency',
                currency: recurring.currency,
              })
            }}
          </span>
        </div>

        <div class="flex items-center gap-2">
          <span
              v-if="recurring.is_active"
              class="rounded-full bg-violet-100 px-2 py-0.5 text-[11px] font-medium
                   text-violet-700 dark:bg-violet-500/15 dark:text-violet-300"
          >
            Active
          </span>
          <span
              v-else
              class="rounded-full bg-zinc-100 px-2 py-0.5 text-[11px] font-medium
                   text-zinc-500 dark:bg-white/5 dark:text-zinc-400"
          >
            Inactive
          </span>
          <span class="text-xs font-medium text-zinc-500 dark:text-zinc-400">
            {{ formatInterval(recurring.interval_count, recurring.interval_unit) }}
          </span>
        </div>

        <div class="flex flex-col gap-2 rounded-xl border border-zinc-100 dark:border-white/5 p-4 text-sm">
          <div class="flex items-center justify-between">
            <span class="text-zinc-400">Started on</span>
            <span class="text-zinc-700 dark:text-zinc-300">{{ formatDate(recurring.start_date) }}</span>
          </div>
          <div class="flex items-center justify-between">
            <span class="text-zinc-400">Next occurrence</span>
            <span class="text-zinc-700 dark:text-zinc-300">{{ formatDate(recurring.next_run_on) }}</span>
          </div>
          <div v-if="recurring.end_date" class="flex items-center justify-between">
            <span class="text-zinc-400">Ends on</span>
            <span class="text-zinc-700 dark:text-zinc-300">{{ formatDate(recurring.end_date) }}</span>
          </div>
          <div v-if="recurring.max_occurrences" class="flex items-center justify-between">
            <span class="text-zinc-400">Occurrences</span>
            <span class="text-zinc-700 dark:text-zinc-300">
              {{ recurring.occurrences_generated }} / {{ recurring.max_occurrences }}
            </span>
          </div>
          <div v-if="recurring.last_generated_on" class="flex items-center justify-between">
            <span class="text-zinc-400">Last generated</span>
            <span class="text-zinc-700 dark:text-zinc-300">{{ formatDate(recurring.last_generated_on) }}</span>
          </div>
          <div v-if="recurring.description" class="flex items-start justify-between gap-4">
            <span class="text-zinc-400 shrink-0">Description</span>
            <span class="text-zinc-700 dark:text-zinc-300 text-right">{{ recurring.description }}</span>
          </div>
        </div>
        <div v-if="revisions"
             class="flex flex-col gap-2 rounded-xl border border-zinc-100 dark:border-white/5 p-4 text-sm">
          <span class="text-zinc-100 font-semibold text-base shrink-0">Revisions</span>
          <div v-for="(revision, index) in revisions" :key="revision.public_id"
               class="flex items-center justify-between gap-4 border border-zinc-100 dark:border-white/5 p-4 rounded-xl"
               :class=" isCurrentRevision(index) ? 'bg-zinc-800 text-zinc-100' : 'text-zinc-400'"
          >
            <div class="flex items-center gap-2">
              <span class="shrink-0">{{ formatDate(revision.effective_from) }}</span>
              <span v-if="isCurrentRevision(index)"
                    class="rounded-full bg-cyant-100 px-2 py-0.5 text-[11px] font-medium
                   text-cyan-700 dark:bg-cyan-500/15 dark:text-cyan-300">
                Current
              </span>
            </div>
            <span>{{
                Number(revision.amount).toLocaleString(getLocale(), {
                  style: 'currency',
                  currency: revision.currency
                })
              }}
            </span>
          </div>
        </div>
      </div>

      <!-- ============ EDIT MODE ============ -->
      <div v-else-if="mode === 'edit'" class="flex flex-col gap-3">
        <div class="flex items-center gap-2 flex-wrap">
          <div class="inline-flex rounded-full bg-zinc-100 dark:bg-white/5 p-0.5 shrink-0">
            <button
                type="button"
                @click="selectedTransactionType = 'expense/income'; entryType = 'expense'"
                class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                :class="selectedTransactionType === 'expense/income'
                  ? 'bg-white dark:bg-zinc-800 text-zinc-900 dark:text-white shadow-sm'
                  : 'text-zinc-500 dark:text-zinc-400'"
            >
              Expense/income
            </button>
            <button
                type="button"
                @click="selectedTransactionType = 'transfer'"
                class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                :class="selectedTransactionType === 'transfer'
                  ? 'bg-white dark:bg-zinc-800 text-zinc-900 dark:text-white shadow-sm'
                  : 'text-zinc-500 dark:text-zinc-400'"
            >
              Transfer
            </button>
          </div>
        </div>

        <!-- Expense / Income -->
        <template v-if="selectedTransactionType === 'expense/income'">
          <div class="flex items-center gap-2 flex-wrap">
            <div class="inline-flex rounded-full bg-zinc-100 dark:bg-white/5 p-0.5 shrink-0">
              <button
                  type="button"
                  @click="setEntryType('expense')"
                  class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                  :class="entryType === 'expense'
                    ? 'bg-white dark:bg-zinc-800 text-orange-600 dark:text-orange-400 shadow-sm'
                    : 'text-zinc-500 dark:text-zinc-400'"
              >
                Dépense
              </button>
              <button
                  type="button"
                  @click="setEntryType('income')"
                  class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                  :class="entryType === 'income'
                    ? 'bg-white dark:bg-zinc-800 text-emerald-600 dark:text-emerald-400 shadow-sm'
                    : 'text-zinc-500 dark:text-zinc-400'"
              >
                Revenu
              </button>
            </div>

            <CategoryPicker
                v-model="form.category_public_id"
                :groups="groupsFor"
                :accent="entryType"
                placeholder="Choose the category"
            />

            <AppSelect
                v-model="form.account_public_id as string"
                :options="accountOptions"
                placeholder="Choose account"
            />
          </div>
        </template>

        <!-- Transfer -->
        <template v-else>
          <div class="flex items-center gap-2">
            <AppSelect
                v-model="form.from_account_public_id as string"
                :options="accountOptions"
                placeholder="From account"
                class="flex-1 min-w-0"
            />
            <LucideDynamicIcon name="arrow-right" :size="14" class="text-zinc-400 shrink-0"/>
            <AppSelect
                v-model="form.to_account_public_id as string"
                :options="toAccountOptions"
                placeholder="To account"
                class="flex-1 min-w-0"
            />
          </div>
        </template>

        <div class="flex items-center gap-2">
          <TextInput v-model="form.label" placeholder="Label"/>
          <NumberInput
              v-model.number="form.amount"
              :min="0"
              :currency="currentCurrency"
          />
        </div>

        <input
            v-model="form.description"
            type="text"
            placeholder="Description"
            class="flex-1 min-w-0 rounded-lg border border-zinc-200 dark:border-white/10 bg-white
                 dark:bg-white/5 px-2.5 py-1.5 text-sm text-zinc-900 dark:text-white
                 placeholder:text-zinc-400"
        />

        <!-- Recurrence settings -->
        <div class="flex flex-col gap-3 p-3 rounded-xl border border-zinc-100 dark:border-white/5
                  bg-zinc-50/50 dark:bg-white/2">
          <div class="flex items-center gap-2 flex-wrap">
            <span class="text-xs font-medium text-zinc-500 dark:text-zinc-400">Every</span>
            <input
                v-model.number="form.interval_count"
                type="number"
                min="1"
                class="w-16 rounded-lg border border-zinc-200 dark:border-white/10 bg-white
                     dark:bg-white/5 px-2 py-1.5 text-sm text-zinc-900 dark:text-white text-center"
            />
            <AppSelect
                v-model="form.interval_unit as string"
                :options="intervalUnitOptions"
                class="w-36"
            />

            <label
                v-if="form.interval_unit === 'month'"
                class="flex items-center gap-1.5 text-xs text-zinc-500 dark:text-zinc-400 ml-2 cursor-pointer"
            >
              <input type="checkbox" v-model="form.anchor_to_month_end"
                     class="rounded border-zinc-300 dark:border-white/20"/>
              Anchor to end of month
            </label>
          </div>

          <div class="flex items-center gap-2">
            <span class="text-xs font-medium text-zinc-500 dark:text-zinc-400 w-14 shrink-0">Starts</span>
            <DayCalendar v-model:booked-from="form.start_date" v-model:booked-to="form.start_date"/>
          </div>

          <div class="flex items-center gap-2">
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
                  width="7rem"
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
            <input type="checkbox" v-model="form.generate_previous_transactions"
                   class="rounded border-zinc-300 dark:border-white/20"/>
            Generate occurrences already due since the start date
          </label>
          <div class="flex gap-4">
            <label class="flex items-center gap-1.5 text-xs text-zinc-500 dark:text-zinc-400 cursor-pointer">
              <input type="checkbox" v-model="form.new_revision"
                     class="rounded border-zinc-300 dark:border-white/20"/>
              Generate new revision
            </label>
            <DayCalendar v-if="form.new_revision" v-model:booked-from="form.revision_effective_from"
                         v-model:booked-to="form.revision_effective_from"/>
          </div>
        </div>
      </div>

      <!-- ============ DELETE CONFIRMATION ============ -->
      <div v-else class="flex flex-col gap-3">
        <div class="flex items-start gap-3 rounded-xl border border-red-200 dark:border-red-900/40
                    bg-red-50 dark:bg-red-900/10 p-4">
          <LucideDynamicIcon name="triangle-alert" :size="18" class-name="text-red-500 shrink-0 mt-0.5"/>
          <p class="text-sm text-red-700 dark:text-red-300">
            This action cannot be reversed. The recurring transaction <strong>« {{ recurring.label }} »</strong>
            and its future occurrences will be permanently deleted.
          </p>
        </div>
      </div>
    </template>

    <template #footer>
      <!-- VIEW footer: delete / edit -->
      <div v-if="mode === 'view'" class="flex items-center justify-between gap-3">
        <button
            type="button"
            @click="mode = 'confirm-delete'"
            class="flex items-center gap-1.5 text-sm px-4 py-2 rounded-full text-red-500
                 hover:bg-red-50 dark:hover:bg-red-900/10 transition"
        >
          <LucideDynamicIcon name="trash-2" :size="14"/>
          Delete
        </button>
        <button
            type="button"
            @click="startEdit"
            class="text-sm font-medium px-4 py-2 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900
                 hover:opacity-90 transition"
        >
          Update
        </button>
      </div>

      <!-- EDIT footer: cancel / save -->
      <div v-else-if="mode === 'edit'" class="flex items-center justify-end gap-2">
        <button
            type="button"
            @click="cancelEdit"
            class="text-sm px-4 py-2 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition"
        >
          Cancel
        </button>
        <button
            type="button"
            :disabled="!isValid"
            @click="saveEdit"
            class="text-sm font-medium px-4 py-2 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900
                 disabled:opacity-30 disabled:cursor-not-allowed hover:opacity-90 transition"
        >
          Save
        </button>
      </div>

      <!-- DELETE CONFIRM footer: cancel / confirm -->
      <div v-else class="flex items-center justify-end gap-2">
        <button
            type="button"
            @click="mode = 'view'"
            class="text-sm px-4 py-2 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition"
        >
          Cancel
        </button>
        <button
            type="button"
            @click="confirmDelete"
            class="text-sm font-medium px-4 py-2 rounded-full bg-red-500 text-white hover:opacity-90 transition"
        >
          Confirm deletion
        </button>
      </div>
    </template>
  </BaseModal>
</template>