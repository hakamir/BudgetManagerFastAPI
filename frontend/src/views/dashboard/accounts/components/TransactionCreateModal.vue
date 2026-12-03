<script setup lang="ts">
import {ref, computed, nextTick, onMounted, watch} from 'vue'
import {useI18n} from 'vue-i18n'
import type {CategoryGroupsWithCategoriesByTransactionType} from '@api/category.ts'
import {
  TransactionKind,
  type TransactionEntryWrite,
  type TransactionTransferWrite,
  type TransactionCreate
} from '@api/transaction.ts'
import {useAccountStore} from '@stores/account.ts'
import BaseModal from '@components/modal/BaseModal.vue'
import CategoryPicker from '@components/CategoryPicker.vue'
import {Trash, Plus, FolderPlus, ArrowRight} from '@lucide/vue';
import DayCalendar from "@components/calendar/DayCalendar.vue";
import AppSelect, {type SelectOption} from "@components/inputs/AppSelect.vue";
import MoneyInput from "@components/inputs/MoneyInput.vue";
import SlidingTabs, {type SlidingTabItem} from "@components/inputs/SlidingTabs.vue";

type TransactionType = 'expense' | 'income'
type TransactionSelector = 'expense/income' | 'transfer'

interface TransactionEntry {
  id: string
  label: string
  amount: number | null
  booked_on: string
  description: string
}

interface CategoryBlock {
  id: string
  type: TransactionType
  category_public_id: string | null
  entries: TransactionEntry[]
}

interface TransferEntry {
  id: string
  label: string
  description: string
  amount: number | null
  booked_on: string
  from_account_public_id: string | null
  to_account_public_id: string | null
}

const {t} = useI18n()

const props = defineProps<{
  modelValue: boolean
  categories: CategoryGroupsWithCategoriesByTransactionType
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  submit: [transactions: TransactionCreate[]]
}>()

// --- account --------------------------------

const accountStore = useAccountStore()

onMounted(async () => {
  if (accountStore.accounts.length === 0) {
    await accountStore.fetchUserAccounts()
  }
})

const selectedAccountId = ref<string | undefined>(undefined)

watch(
    () => accountStore.accounts,
    (accounts) => {
      if (!selectedAccountId.value && accounts.length > 0) {
        selectedAccountId.value = accounts[0].public_id
      }
    },
    {immediate: true},
)

const selectedAccount = computed(() =>
    accountStore.accounts.find((a) => a.public_id === selectedAccountId.value) ?? null,
)

const accountOptions = computed<SelectOption[]>(() =>
    accountStore.accounts.map((a) => ({
      value: a.public_id,
      label: a.label,
    })),
)

const todayLocal = (): string => {
  const d = new Date()
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

// --- expense/income blocks --------------------------------

const groupsFor = (type: TransactionType) => {
  return type === 'expense' ? props.categories.expense : props.categories.income
}

const newEntry = (defaultDate: string): TransactionEntry => {
  return {id: crypto.randomUUID(), label: '', description: '', amount: null, booked_on: defaultDate}
}

const labelRefs: Record<string, HTMLInputElement | null> = {}

const setLabelRef = (id: string, el: Element | null) => {
  labelRefs[id] = el as HTMLInputElement | null
}

const addEntry = (block: CategoryBlock) => {
  const lastEntry = block.entries[block.entries.length - 1]
  const entry = newEntry(lastEntry ? lastEntry.booked_on : todayLocal())
  block.entries.push(entry)
  nextTick(() => labelRefs[entry.id]?.focus())
}

const removeEntry = (block: CategoryBlock, entryId: string) => {
  if (block.entries.length === 1) return
  block.entries = block.entries.filter((e) => e.id !== entryId)
}

const onEntryEnter = (block: CategoryBlock, entryIndex: number) => {
  if (entryIndex === block.entries.length - 1) {
    addEntry(block)
  } else {
    labelRefs[block.entries[entryIndex + 1].id]?.focus()
  }
}

const newBlock = (): CategoryBlock => {
  return {
    id: crypto.randomUUID(),
    type: 'expense',
    category_public_id: null,
    entries: [newEntry(todayLocal())],
  }
}

const blocks = ref<CategoryBlock[]>([newBlock()])

const addBlock = () => {
  blocks.value.push(newBlock())
}

const removeBlock = (blockId: string) => {
  if (blocks.value.length === 1) return
  blocks.value = blocks.value.filter((b) => b.id !== blockId)
}

const setBlockType = (block: CategoryBlock, type: TransactionType) => {
  if (block.type === type) return
  block.type = type
  block.category_public_id = null
}

// --- transfer entries --------------------------------

const transferLabelRefs: Record<string, HTMLInputElement | null> = {}

const setTransferLabelRef = (id: string, el: Element | null) => {
  transferLabelRefs[id] = el as HTMLInputElement | null
}

const newTransfer = (defaultDate: string): TransferEntry => {
  return {
    id: crypto.randomUUID(),
    label: '',
    description: '',
    amount: null,
    booked_on: defaultDate,
    from_account_public_id: selectedAccountId.value ?? null,
    to_account_public_id: null,
  }
}

const transfers = ref<TransferEntry[]>([newTransfer(todayLocal())])

const addTransfer = () => {
  const last = transfers.value[transfers.value.length - 1]
  const entry = newTransfer(last ? last.booked_on : todayLocal())
  if (last) {
    entry.from_account_public_id = last.from_account_public_id
    entry.to_account_public_id = last.to_account_public_id
  }
  transfers.value.push(entry)
  nextTick(() => transferLabelRefs[entry.id]?.focus())
}

const removeTransfer = (entryId: string) => {
  if (transfers.value.length === 1) return
  transfers.value = transfers.value.filter((e) => e.id !== entryId)
}

const onTransferEnter = (entryIndex: number) => {
  if (entryIndex === transfers.value.length - 1) {
    addTransfer()
  } else {
    transferLabelRefs[transfers.value[entryIndex + 1].id]?.focus()
  }
}

const accountCurrency = (accountId: string | null): string => {
  return accountStore.accounts.find((a) => a.public_id === accountId)?.currency ?? 'EUR'
}

// --- validation / totals ---------------------------------------------------

const totalCount = computed(() =>
    selectedTransactionType.value === 'transfer'
        ? transfers.value.length
        : blocks.value.reduce((sum, b) => sum + b.entries.length, 0),
)

const isEntriesValid = computed(() => {
  if (!selectedAccountId.value) return false
  if (blocks.value.length === 0) return false
  return blocks.value.every((b) => {
    if (!b.category_public_id || b.entries.length === 0) return false
    return b.entries.every((e) => !!e.label.trim() && typeof e.amount === 'number' && e.amount > 0)
  })
})

const isTransfersValid = computed(() => {
  if (transfers.value.length === 0) return false
  return transfers.value.every((e) => {
    if (!e.from_account_public_id || !e.to_account_public_id) return false
    if (e.from_account_public_id === e.to_account_public_id) return false
    return !!e.label.trim() && typeof e.amount === 'number' && e.amount > 0
  })
})

const isValid = computed(() =>
    selectedTransactionType.value === 'transfer' ? isTransfersValid.value : isEntriesValid.value,
)

const netTotal = computed(() =>
    blocks.value.reduce(
        (sum, b) =>
            sum + b.entries.reduce((s, e) => s + (b.type === 'income' ? (e.amount ?? 0) : -(e.amount ?? 0)), 0),
        0,
    ),
)

const transferTotal = computed(() =>
    transfers.value.reduce((sum, e) => sum + (e.amount ?? 0), 0),
)

const close = () => {
  emit('update:modelValue', false)
}

const resetForm = () => {
  blocks.value = [newBlock()]
  transfers.value = [newTransfer(todayLocal())]
}

const submit = () => {
  if (!isValid.value) return

  let payload: TransactionCreate[]

  if (selectedTransactionType.value === 'transfer') {
    payload = transfers.value.map((entry): TransactionTransferWrite => ({
      kind: TransactionKind.TRANSFER,
      currency: accountCurrency(entry.from_account_public_id),
      from_account_public_id: entry.from_account_public_id as string,
      to_account_public_id: entry.to_account_public_id as string,
      amount: entry.amount as number,
      label: entry.label.trim(),
      description: entry.description.trim(),
      booked_on: entry.booked_on,
    }))
  } else {
    if (!selectedAccount.value) return
    const account = selectedAccount.value
    payload = blocks.value.flatMap((block) =>
        block.entries.map((entry): TransactionEntryWrite => ({
          kind: block.type === 'expense' ? TransactionKind.EXPENSE : TransactionKind.INCOME,
          category_public_id: block.category_public_id as string,
          account_public_id: account.public_id,
          currency: account.currency,
          amount: entry.amount as number,
          label: entry.label.trim(),
          description: entry.description.trim(),
          booked_on: entry.booked_on,
        })),
    )
  }

  emit('submit', payload)
  resetForm()
  close()
}

const transactionType: SlidingTabItem<TransactionSelector>[] = [
  {label: 'Expense/income', id: 'expense/income'},
  {label: 'Transfer', id: 'transfer'},
]

const selectedTransactionType = ref<TransactionSelector>('expense/income')

</script>

<template>
  <BaseModal
      :model-value="modelValue"
      @update:model-value="(v) => emit('update:modelValue', v)"
      :title="totalCount > 1
        ? `${t('common.financial.transactionCount', {count: totalCount})}`
        : t('dashboard.transactions.modalBaseTitle')"
      max-width="max-w-2xl"
  >
    <div class="flex flex-col gap-3" @keydown.ctrl.enter.prevent="submit" @keydown.meta.enter.prevent="submit">
      <div class="flex justify-end">
        <SlidingTabs :items="transactionType" v-model="selectedTransactionType"></SlidingTabs>
      </div>

      <!-- ============ EXPENSE / INCOME ============ -->
      <template v-if="selectedTransactionType === 'expense/income'">
        <AppSelect
            v-model="selectedAccountId as string"
            :options="accountOptions"
            placeholder="Choose account"
        />
        <TransitionGroup
            enter-active-class="transition duration-150 ease-out"
            enter-from-class="opacity-0 -translate-y-1"
            enter-to-class="opacity-100 translate-y-0"
            leave-active-class="transition duration-100 ease-in"
            leave-from-class="opacity-100"
            leave-to-class="opacity-0"
        >
          <div
              v-for="block in blocks"
              :key="block.id"
              class="flex flex-col gap-3 p-3 rounded-xl border border-zinc-100 dark:border-white/5
                   bg-zinc-50/50 dark:bg-white/2"
          >
            <!-- Block header: type + category -->
            <div class="flex items-center justify-between gap-2 flex-wrap">
              <div class="flex items-center gap-2 flex-wrap">
                <div class="inline-flex rounded-full bg-zinc-100 dark:bg-white/5 p-0.5 shrink-0">
                  <button
                      type="button"
                      @click="setBlockType(block, 'expense')"
                      class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                      :class="
                      block.type === 'expense'
                        ? 'bg-white dark:bg-zinc-800 text-orange-600 dark:text-orange-400 shadow-sm'
                        : 'text-zinc-500 dark:text-zinc-400'
                    "
                  >
                    {{t('common.financial.expense')}}
                  </button>
                  <button
                      type="button"
                      @click="setBlockType(block, 'income')"
                      class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                      :class="
                      block.type === 'income'
                        ? 'bg-white dark:bg-zinc-800 text-emerald-600 dark:text-emerald-400 shadow-sm'
                        : 'text-zinc-500 dark:text-zinc-400'
                    "
                  >
                    {{t('common.financial.income')}}
                  </button>
                </div>

                <CategoryPicker
                    v-model="block.category_public_id"
                    :groups="groupsFor(block.type)"
                    :accent="block.type"
                    :placeholder="t('dashboard.transactions.categoryPickerPlaceholder')"
                />
              </div>

              <button
                  v-if="blocks.length > 1"
                  type="button"
                  @click="removeBlock(block.id)"
                  title="Supprimer cette catégorie et ses transactions"
                  class="shrink-0 rounded-lg p-1.5 text-zinc-300 hover:text-red-500 transition"
              >
                <Trash :size="14"/>
              </button>
            </div>

            <!-- Entries: date, label, amount -->
            <div class="flex flex-col gap-2">
              <TransitionGroup
                  enter-active-class="transition duration-150 ease-out"
                  enter-from-class="opacity-0 -translate-y-1"
                  enter-to-class="opacity-100 translate-y-0"
                  leave-active-class="transition duration-100 ease-in"
                  leave-from-class="opacity-100"
                  leave-to-class="opacity-0"
              >
                <div v-for="(entry, entryIndex) in block.entries" :key="entry.id" class="flex flex-col gap-2">
                  <div class="flex items-center gap-2">
                    <DayCalendar v-model:booked-from="entry.booked_on" v-model:booked-to="entry.booked_on"/>

                    <input
                        :ref="(el) => setLabelRef(entry.id, el as Element | null)"
                        v-model="entry.label"
                        type="text"
                        :placeholder="t('dashboard.accounts.details.editModal.labelPlaceholder')"
                        @keydown.enter.prevent="onEntryEnter(block, entryIndex)"
                        class="flex-1 min-w-0 rounded-lg border border-zinc-200 dark:border-white/10 bg-white
                           dark:bg-white/5 px-2.5 py-1.5 text-sm text-zinc-900 dark:text-white
                           placeholder:text-zinc-400"
                    />

                    <MoneyInput
                        v-model.number="entry.amount"
                        :min="0"
                        width="9rem"
                        :currency="selectedAccount?.currency ?? 'EUR'"
                    />

                    <button
                        v-if="block.entries.length > 1"
                        type="button"
                        @click="removeEntry(block, entry.id)"
                        class="shrink-0 rounded-lg p-1.5 text-zinc-300 hover:text-red-500 transition"
                    >
                      <Trash :size="14"/>
                    </button>
                  </div>
                  <input
                      v-model="entry.description"
                      type="text"
                      :placeholder="t('dashboard.transactions.descriptionPlaceholder')"
                      @keydown.enter.prevent="onEntryEnter(block, entryIndex)"
                      class="flex-1 min-w-0 rounded-lg border border-zinc-200 dark:border-white/10 bg-white
                           dark:bg-white/5 px-2.5 py-1.5 text-sm text-zinc-900 dark:text-white
                           placeholder:text-zinc-400"
                  >
                </div>
              </TransitionGroup>
            </div>

            <button
                type="button"
                @click="addEntry(block)"
                class="flex items-center justify-center gap-1.5 self-start text-xs font-medium px-3 py-1.5 rounded-lg
                     border border-dashed border-zinc-200 dark:border-white/10 text-zinc-400 hover:text-zinc-600
                     hover:border-zinc-300 dark:hover:text-zinc-300 transition"
            >
              <Plus :size="13"/>
              {{ t('dashboard.transactions.addTransaction') }}
              <span class="text-zinc-300 dark:text-zinc-600">·</span>
              <span class="text-zinc-300 dark:text-zinc-600">{{ t('dashboard.transactions.enterKey') }} ↵</span>
            </button>
          </div>
        </TransitionGroup>

        <button
            type="button"
            @click="addBlock"
            class="flex items-center justify-center gap-1.5 text-xs font-medium py-2 rounded-xl border border-dashed
                 border-zinc-300 dark:border-white/20 text-zinc-500 dark:text-zinc-400 hover:text-zinc-700
                 hover:border-zinc-400 dark:hover:text-zinc-200 transition"
        >
          <FolderPlus :size="14"/>
          {{ t('dashboard.transactions.addCategory') }}
        </button>
      </template>

      <!-- ============ TRANSFER ============ -->
      <template v-else>
        <TransitionGroup
            enter-active-class="transition duration-150 ease-out"
            enter-from-class="opacity-0 -translate-y-1"
            enter-to-class="opacity-100 translate-y-0"
            leave-active-class="transition duration-100 ease-in"
            leave-from-class="opacity-100"
            leave-to-class="opacity-0"
        >
          <div
              v-for="(entry, entryIndex) in transfers"
              :key="entry.id"
              class="flex flex-col gap-2 p-3 rounded-xl border border-zinc-100 dark:border-white/5
                   bg-zinc-50/50 dark:bg-white/2"
          >
            <div class="flex items-center justify-between gap-2 flex-wrap">
              <div class="flex items-center gap-2 flex-1 min-w-0">
                <AppSelect
                    v-model="entry.from_account_public_id as string"
                    :options="accountOptions"
                    placeholder="From account"
                    class="flex-1 min-w-0"
                />
                <ArrowRight :size="14" class="text-zinc-400 shrink-0"/>
                <AppSelect
                    v-model="entry.to_account_public_id as string"
                    :options="accountOptions.filter((o) => o.value !== entry.from_account_public_id)"
                    placeholder="To account"
                    class="flex-1 min-w-0"
                />
              </div>

              <button
                  v-if="transfers.length > 1"
                  type="button"
                  @click="removeTransfer(entry.id)"
                  class="shrink-0 rounded-lg p-1.5 text-zinc-300 hover:text-red-500 transition"
              >
                <Trash :size="14"/>
              </button>
            </div>

            <div class="flex items-center gap-2">
              <DayCalendar v-model:booked-from="entry.booked_on" v-model:booked-to="entry.booked_on"/>

              <input
                  :ref="(el) => setTransferLabelRef(entry.id, el as Element | null)"
                  v-model="entry.label"
                  type="text"
                  placeholder="Label"
                  @keydown.enter.prevent="onTransferEnter(entryIndex)"
                  class="flex-1 min-w-0 rounded-lg border border-zinc-200 dark:border-white/10 bg-white
                       dark:bg-white/5 px-2.5 py-1.5 text-sm text-zinc-900 dark:text-white
                       placeholder:text-zinc-400"
              />

              <MoneyInput
                  v-model.number="entry.amount"
                  :min="0"
                  width="9rem"
                  :currency="accountCurrency(entry.from_account_public_id)"
              />
            </div>

            <input
                v-model="entry.description"
                type="text"
                placeholder="Description"
                @keydown.enter.prevent="onTransferEnter(entryIndex)"
                class="flex-1 min-w-0 rounded-lg border border-zinc-200 dark:border-white/10 bg-white
                     dark:bg-white/5 px-2.5 py-1.5 text-sm text-zinc-900 dark:text-white
                     placeholder:text-zinc-400"
            >
          </div>
        </TransitionGroup>

        <button
            type="button"
            @click="addTransfer"
            class="flex items-center justify-center gap-1.5 text-xs font-medium py-2 rounded-xl border border-dashed
                 border-zinc-300 dark:border-white/20 text-zinc-500 dark:text-zinc-400 hover:text-zinc-700
                 hover:border-zinc-400 dark:hover:text-zinc-200 transition"
        >
          <Plus :size="14"/>
          Add transfer
          <span class="text-zinc-300 dark:text-zinc-600">·</span>
          <span class="text-zinc-300 dark:text-zinc-600">Enter ↵</span>
        </button>
      </template>
    </div>

    <template #footer>
      <div class="flex items-center justify-between gap-3">
        <div class="text-xs text-zinc-500 dark:text-zinc-400">
          <span v-if="totalCount > 1">{{ totalCount }} transactions · </span>
          <template v-if="selectedTransactionType === 'expense/income'">
            {{t('common.financial.balance')}}
            <span
                class="font-mono font-medium"
                :class="netTotal >= 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-zinc-700 dark:text-zinc-200'"
            >
              {{ netTotal >= 0 ? '+' : '' }}{{ netTotal.toLocaleString('fr-FR', {style: 'currency', currency: 'EUR'}) }}
            </span>
          </template>
          <template v-else>
            {{t('dashboard.transactions.totalTransferred')}}
            <span class="font-mono font-medium text-zinc-700 dark:text-zinc-200">
              {{ transferTotal.toLocaleString('fr-FR', {style: 'currency', currency: 'EUR'}) }}
            </span>
          </template>
        </div>
        <div class="flex items-center gap-2">
          <button
              type="button"
              @click="close"
              class="text-sm px-4 py-2 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition"
          >
            {{t('common.ui.cancel')}}
          </button>
          <button
              type="button"
              :disabled="!isValid"
              @click="submit"
              class="text-sm font-medium px-4 py-2 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900
                   disabled:opacity-30 disabled:cursor-not-allowed hover:opacity-90 transition"
          >
            {{ totalCount > 1 ? t('common.ui.createMultiple', totalCount) : t('common.ui.create') }}
          </button>
        </div>
      </div>
    </template>
  </BaseModal>
</template>