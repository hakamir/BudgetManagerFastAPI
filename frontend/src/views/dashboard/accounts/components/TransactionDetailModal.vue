<script setup lang="ts">
import {ref, computed, watch, onMounted} from 'vue'
import {useI18n} from 'vue-i18n'
import type {CategoryGroupsWithCategoriesByTransactionType} from '@api/category.ts'
import type {TransactionOut, TransactionUpdate} from '@api/transaction.ts'
import {TransactionKind} from '@api/transaction.ts'
import {useAccountStore} from '@stores/account.ts'
import BaseModal from '@components/modal/BaseModal.vue'
import CategoryPicker from '@components/CategoryPicker.vue'
import AppSelect from '@components/inputs/AppSelect.vue'
import type {SelectOption} from '@components/inputs/AppSelect.vue'
import LucideDynamicIcon from '@components/icons/LucideDynamicIcon.vue'
import DayCalendar from "@components/calendar/DayCalendar.vue";
import MoneyInput from "@components/inputs/MoneyInput.vue";
import TextInput from "@components/inputs/TextInput.vue";
import useRecurringStore from "@stores/recurring.ts";
import {Trash, TriangleAlert, CircleX} from "@lucide/vue"

type TransactionType = 'expense' | 'income' | 'transfer'
type ViewMode = 'view' | 'edit' | 'confirm-delete' | 'link-recurring'

const props = defineProps<{
  modelValue: boolean
  transaction: TransactionOut | null
  categories: CategoryGroupsWithCategoriesByTransactionType
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  update: [publicId: string, payload: TransactionUpdate]
  delete: [publicId: string]
  linkRecurring: [publicId: string]
}>()

const {t, locale} = useI18n()

const mode = ref<ViewMode>('view')

watch(
    () => props.transaction?.public_id,
    () => (mode.value = 'view'),
)

// --- accounts ---

const accountStore = useAccountStore()
const recurringStore = useRecurringStore()

onMounted(async () => {
  if (accountStore.accounts.length === 0) {
    await accountStore.fetchUserAccounts()
  }
})

const accountOptions = computed<SelectOption[]>(() =>
    accountStore.accounts.map((a) => ({value: a.public_id, label: a.label})),
)

const selectedAccountId = ref<string | undefined>(undefined)

const recurringOptions = computed<SelectOption[]>(() =>
    recurringStore.recurring.map((r) => ({value: r.public_id, label: r.label})),
)

const selectedRecurringId = ref<string | undefined>(undefined)

const selectedRecurring = computed(() =>
    recurringStore.recurring.find((r) => r.public_id === selectedRecurringId.value) ?? null,
)

const selectedRecurringCategoryId = ref<string | null>(null)
watch(selectedRecurring, (recurring) => {
  selectedRecurringCategoryId.value = recurring?.category?.public_id ?? null
})

const selectedRecurringCategoryType = ref<'income' | 'expense'>('income')

const findCategoryType = (categoryId: string | null): 'income' | 'expense' => {
  if (!categoryId) return 'income'

  if (
      props.categories.expense.some(group =>
          group.categories.some(category => category.public_id === categoryId)
      )
  ) {
    return 'expense'
  }

  return 'income'
}

watch(selectedRecurringCategoryId, (categoryId) => {
  selectedRecurringCategoryType.value = findCategoryType(categoryId)
})

const selectedRecurringAccountId = ref<string | null>(null)
watch(selectedRecurring, (recurring) => {
  selectedRecurringAccountId.value = recurring?.accounts[0].public_id ?? null
})

const selectedAccount = computed(() =>
    accountStore.accounts.find((a) => a.public_id === selectedAccountId.value) ?? null,
)

// --- edit form state -----------------------------------------------------

const toDateInputValue = (value: Date | string): string => {
  const date = value instanceof Date ? value : new Date(value)
  const y = date.getFullYear()
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

const form = ref({
  type: 'expense' as TransactionType,
  category_public_id: null as string | null,
  label: '',
  amount: null as number | null,
  booked_on: '',
  description: '',
})

// The form (and account picker) reinitialize on displayed transaction on each open — including the account,
// absent from the form before.
watch(
    () => props.transaction,
    (tx) => {
      if (!tx) return
      form.value = {
        type: tx.kind,
        category_public_id: tx.category?.public_id ?? null,
        label: tx.label,
        amount: Number(tx.amount),
        booked_on: toDateInputValue(tx.booked_on),
        description: tx.description ?? '',
      }
      selectedAccountId.value = tx.account?.public_id ?? undefined
    },
    {immediate: true},
)

const groupsFor = (type: TransactionType) => {
  return type === 'expense' ? props.categories.expense : props.categories.income
}

const setFormType = (type: TransactionType) => {
  if (form.value.type === type) return
  form.value.type = type
  form.value.category_public_id = null
}

const isValid = computed(
    () => !!form.value.category_public_id
        && !!form.value.label.trim()
        && typeof form.value.amount === 'number'
        && form.value.amount > 0
        && !!selectedAccountId.value,
)

const isValidLinkRecurring = computed(() => selectedRecurring === undefined)

const saveEdit = () => {
  if (!isValid.value || !props.transaction || !selectedAccount.value) return

  const account = selectedAccount.value

  // Complete replacement (PUT = TransactionReplace = TransactionCreate):
  // the picker only shows expense/income, so this modal never produces
  // a payload transfer — the union reduce itself here to TransactionEntryWrite.
  emit('update', props.transaction.public_id, {
    kind: form.value.type === 'income' ? TransactionKind.INCOME : TransactionKind.EXPENSE,
    category_public_id: form.value.category_public_id as string,
    account_public_id: account.public_id,
    currency: account.currency,
    label: form.value.label.trim(),
    description: form.value.description.trim(),
    amount: form.value.amount as number,
    booked_on: form.value.booked_on,
  })
  close()
}

const saveLinkRecurring = () => {
  if (selectedRecurring === undefined || !props.transaction) return

  emit('linkRecurring', props.transaction.public_id)
  close()
}

const confirmDelete = () => {
  if (!props.transaction) return
  emit('delete', props.transaction.public_id)
  close()
}

const close = () => {
  emit('update:modelValue', false)
}

const title = computed(() => {
  if (mode.value === 'edit') return t("dashboard.accounts.details.title.edit")
  if (mode.value === 'confirm-delete') return t("dashboard.accounts.details.title.delete")
  if (mode.value === 'link-recurring') return t("dashboard.accounts.details.title.link")
  return t("dashboard.accounts.details.title.view")
})

const categoryPickerType = computed<'expense' | 'income'>(() =>
    form.value.type === 'income' ? 'income' : 'expense',
)

const linkToExistingRecurring = () => {
  mode.value = 'link-recurring'
  if (!props.transaction) return
  recurringStore.fetchRecurringList()
}

const differRecurringAmount = computed(() => form.value.amount !== Number(selectedRecurring.value?.accounts[0].amount))

</script>

<template>
  <BaseModal
      :model-value="modelValue"
      @update:model-value="(v) => emit('update:modelValue', v)"
      :title="title"
      max-width="max-w-xl"
  >
    <template v-if="transaction">

      <!-- ============ VIEW MODE ============ -->
      <div v-if="mode === 'view'" class="flex flex-col gap-5">
        <div class="flex items-center gap-3">
          <div
              class="flex items-center justify-center w-11 h-11 rounded-xl shrink-0"
              :class="transaction.kind === 'income'
                ? 'bg-emerald-500/10 text-emerald-500'
                : 'bg-orange-500/10 text-orange-700'"
          >
            <LucideDynamicIcon :name="transaction.category?.icon?.src" :size="20"/>
          </div>
          <div class="flex flex-col min-w-0">
            <span class="text-base font-medium text-zinc-900 dark:text-white truncate">
              {{ transaction.label }}
            </span>
            <span class="text-xs text-zinc-500 dark:text-zinc-400">
              {{ transaction.category?.name }}
            </span>
          </div>
          <span
              class="ml-auto font-mono text-lg font-semibold tabular-nums shrink-0"
              :class="transaction.kind === 'income'
                ? 'text-emerald-500 dark:text-emerald-400'
                : 'text-zinc-900 dark:text-white'"
          >
            {{ transaction.kind === 'income' ? '+' : '-' }}{{
              Math.abs(transaction.amount).toLocaleString(locale, {
                style: 'currency',
                currency: transaction.currency,
              })
            }}
          </span>
        </div>

        <div class="flex flex-col gap-2 rounded-xl border border-zinc-100 dark:border-white/5 p-4 text-sm">
          <div class="flex items-center justify-between">
            <span class="text-zinc-400">Date</span>
            <span class="text-zinc-700 dark:text-zinc-300">
              {{
                new Date(transaction.booked_on).toLocaleDateString(locale, {
                  day: 'numeric', month: 'long', year: 'numeric',
                })
              }}
            </span>
          </div>
          <div v-if="transaction.description" class="flex items-start justify-between gap-4">
            <span class="text-zinc-400 shrink-0">Description</span>
            <span class="text-zinc-700 dark:text-zinc-300 text-right">{{ transaction.description }}</span>
          </div>
          <div v-if="transaction.recurring_transaction" class="flex items-start justify-between gap-4">
            <span class="text-zinc-400 shrink-0">Recurring</span>
            <span
                class="rounded-full bg-sky-100 px-2 py-0.5 text-[12px] font-medium text-sky-700 dark:bg-sky-500/15 dark:text-sky-300">
              {{ transaction.recurring_transaction.label }}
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
                @click="setFormType('expense')"
                class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                :class="form.type === 'expense'
                  ? 'bg-white dark:bg-zinc-800 text-orange-600 dark:text-orange-400 shadow-sm'
                  : 'text-zinc-500 dark:text-zinc-400'"
            >
              Dépense
            </button>
            <button
                type="button"
                @click="setFormType('income')"
                class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                :class="form.type === 'income'
                  ? 'bg-white dark:bg-zinc-800 text-emerald-600 dark:text-emerald-400 shadow-sm'
                  : 'text-zinc-500 dark:text-zinc-400'"
            >
              Revenu
            </button>
          </div>

          <CategoryPicker
              v-model="form.category_public_id"
              :groups="groupsFor(form.type)"
              :accent="categoryPickerType"
              :placeholder="t('dashboard.account.editModal.categoryPickerPlaceholder')"
          />

          <AppSelect
              v-model="selectedAccountId as string"
              :options="accountOptions"
              :placeholder="t('dashboard.account.editModal.AccountSelectorPlaceholder')"
          />
        </div>

        <div class="flex items-center gap-2">
          <DayCalendar v-model:booked-from="form.booked_on" v-model:booked-to="form.booked_on"/>
          <TextInput v-model="form.label" :placeholder="t('dashboard.accounts.details.editModal.labelPlaceholder')"/>
          <MoneyInput
              v-model.number="form.amount"
              :min="0"
              :currency="transaction.currency"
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
        <div class="flex justify-end">
          <button @click="linkToExistingRecurring"
                  class="flex min-w-0 rounded-lg border border-zinc-200 dark:border-white/10 bg-white
                 dark:bg-white/10 px-2.5 py-1.5 text-sm text-zinc-900 dark:text-white
                 placeholder:text-zinc-400 hover:bg-zinc-100 dark:hover:bg-white/5 transition">
            {{t('dashboard.accounts.details.linkButton')}}
          </button>
        </div>
      </div>

      <!-- ============ DELETE CONFIRMATION ============ -->
      <div v-else-if="mode === 'confirm-delete'" class="flex flex-col gap-3">
        <div class="flex items-start gap-3 rounded-xl border border-red-200 dark:border-red-900/40
                    bg-red-50 dark:bg-red-900/10 p-4">
          <TriangleAlert :size="18" class-name="text-red-500 shrink-0 mt-0.5"/>
          <p class="text-sm text-red-700 dark:text-red-300">
            {{ t('dashboard.accounts.details.deleteModal.warning', {label: transaction.label}) }}
          </p>
        </div>
      </div>

      <!-- ============ LINK TO RECURRING ============ -->
      <div v-else class="flex flex-col gap-3">
        <AppSelect
            v-model="selectedRecurringId as string"
            :options="recurringOptions"
            :placeholder="t('dashboard.accounts.details.recurringModal.selectPlaceholder')"
        />
        <div v-if="selectedRecurringId != undefined" class="flex flex-col gap-3">
          <div class="flex items-center gap-2 flex-wrap">
            <CategoryPicker
                v-model="selectedRecurringCategoryId"
                :groups="groupsFor(selectedRecurringCategoryType)"
                :accent="selectedRecurringCategoryType"
                placeholder="Choose the category"
                disabled
            />

            <AppSelect
                v-model="selectedRecurringAccountId as string"
                :options="accountOptions"
                placeholder="Choose account"
                disabled
            />
          </div>

          <div class="flex items-center gap-2">
            <DayCalendar v-model:booked-from="form.booked_on" v-model:booked-to="form.booked_on" disabled/>
            <TextInput v-model="form.label" placeholder="Label" disabled/>
            <MoneyInput
                v-model.number="form.amount"
                :min="0"
                :currency="transaction.currency"
                :error="differRecurringAmount"
                :disabled="true"
            />
          </div>

          <input
              v-model="form.description"
              type="text"
              placeholder="Description"
              disabled
              class="flex-1 min-w-0 rounded-lg border border-zinc-200 dark:border-white/10 bg-white
                 dark:bg-white/5 px-2.5 py-1.5 text-sm text-zinc-900 dark:text-white
                 placeholder:text-zinc-400 disabled:opacity-50 disabled:cursor-not-allowed"
          />
        </div>
      </div>
    </template>

    <template v-else>
      <!-- ============ ERROR ============ -->
      <div class="flex flex-col gap-3">
        <div class="flex items-center gap-3 rounded-xl border border-orange-200 dark:border-orange-900/40
                    bg-orange-50 dark:bg-orange-900/10 p-4">
          <CircleX :size="24" class-name="text-orange-500 shrink-0 mt-0.5"/>
          <span class="text-sm text-orange-700 dark:text-orange-300">
            {{ t('dashboard.accounts.details.error.wentWrong') }}
          </span>
        </div>
        <p class="text-sm text-orange-700 dark:text-orange-300 ps-4">
          {{ t('dashboard.accounts.details.error.transactionNotFound') }}
        </p>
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
          <Trash :size="14"/>
          {{ t('common.ui.delete') }}
        </button>
        <button
            type="button"
            @click="mode = 'edit'"
            class="text-sm font-medium px-4 py-2 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900
                 hover:opacity-90 transition"
        >
          {{ t('common.ui.update') }}
        </button>
      </div>

      <!-- EDIT footer: cancel / save -->
      <div v-else-if="mode === 'edit'" class="flex items-center justify-end gap-2">
        <button
            type="button"
            @click="mode = 'view'"
            class="text-sm px-4 py-2 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition"
        >
          {{ t('common.ui.cancel') }}
        </button>
        <button
            type="button"
            :disabled="!isValid"
            @click="saveEdit"
            class="text-sm font-medium px-4 py-2 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900
                 disabled:opacity-30 disabled:cursor-not-allowed! hover:opacity-90 transition"
        >
          {{ t('common.ui.save') }}
        </button>
      </div>

      <!-- DELETE CONFIRM footer: cancel / confirm -->
      <div v-else-if="mode === 'confirm-delete'" class="flex items-center justify-end gap-2">
        <button
            type="button"
            @click="mode = 'view'"
            class="text-sm px-4 py-2 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition"
        >
          {{ t('common.ui.cancel') }}
        </button>
        <button
            type="button"
            @click="confirmDelete"
            class="text-sm font-medium px-4 py-2 rounded-full bg-red-500 text-white hover:opacity-90 transition"
        >
          {{ t('dashboard.accounts.details.deleteModal.confirm') }}
        </button>
      </div>

      <div v-else class="flex items-center gap-2"
           :class="differRecurringAmount && selectedRecurring ? 'justify-between' : 'justify-end'">
        <div v-if="differRecurringAmount && selectedRecurring" class="flex flex-col gap-1">
          <span class="text-sm text-orange-500">{{t('dashboard.accounts.details.linkModal.warningDiffer')}}</span>
          <span class="text-xs text-zinc-500">{{t('dashboard.accounts.details.linkModal.warningDifferNote')}}</span>
        </div>
        <div class="flex items-center gap-2">
          <button
              type="button"
              @click="mode = 'edit'"
              class="text-sm px-4 py-2 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition"
          >
            {{ t('common.ui.cancel')}}
          </button>
          <button
              type="button"
              :disabled="!isValidLinkRecurring"
              @click="saveLinkRecurring"
              class="text-sm font-medium px-4 py-2 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900
                 disabled:opacity-30 disabled:cursor-not-allowed! hover:opacity-90 transition"
          >
            {{ t('common.ui.save') }}
          </button>
        </div>
      </div>
    </template>
  </BaseModal>
</template>