<script setup lang="ts">
import BaseModal from "@components/modal/BaseModal.vue";
import {computed, onMounted, onUnmounted, ref, watch} from "vue";
import AppSelect, {type SelectOption} from "@components/inputs/AppSelect.vue";
import {useAccountStore} from "@stores/account.ts";
import {ArrowLeftRight} from "@lucide/vue";
import LucideDynamicIcon from "@components/icons/LucideDynamicIcon.vue";
import type {TransactionOut} from "@api/transaction.ts";
import {useTransactionStore} from "@stores/transaction.ts";
import {getLocale} from "@utils/locale.ts";
import type {SharingGroupOut} from "@api/sharing.ts";
import SlidingTabs from "@components/inputs/SlidingTabs.vue";
import {useSharingStore} from "@stores/sharing.ts";

const props = defineProps<{
  modelValue: boolean
  group: SharingGroupOut | undefined
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  link: [payload: string[]]
  unlink: [payload: string[]]
}>()

const sharingStore = useSharingStore()

const close = () => {
  emit('update:modelValue', false)
}

const isValid = computed(() => selectedTransactions.value.length > 0)

const submit = async () => {
  if (!isValid.value) return
  await transactionStore.fetchUserTransactions(true)
  if (mode.value === 'link') emit('link', selectedTransactions.value)
  else emit('unlink', selectedTransactions.value)
  close()
}


// --- MODE ---------------------------------------------------------------------------- //

const mode = ref<'link' | 'unlink'>('link')

const switchMode = (value: 'link' | 'unlink') => {
  mode.value = value
}


// --- INFINITE SCROLL ----------------------------------------------------------------- //

const loadMoreTrigger = ref<HTMLElement | null>(null)
let observer: IntersectionObserver | null = null
const scrollContainer = ref<HTMLElement | null>(null)


// --- LIFECYCLE / INITIALIZATION ------------------------------------------------------- //

onMounted(async () => {
  await accountStore.fetchUserAccounts()
  if (accountStore.accounts.length > 0) {
    await transactionStore.setAccountFilter(accountStore.accounts[0].public_id)
  }

  observer = new IntersectionObserver((entries) => {
        if (entries[0].isIntersecting) {
          transactionStore.fetchUserTransactions()
        }
      },
      {
        root: scrollContainer.value,
        rootMargin: '200px',
        threshold: 0.1,
      }
  )

  if (loadMoreTrigger.value) {
    observer.observe(loadMoreTrigger.value)
  }
})

onUnmounted(() => {
  observer?.disconnect()
})

// --- ACCOUNT ------------------------------------------------------------------------- //

const accountStore = useAccountStore()

onMounted(async () => {
  if (accountStore.accounts.length === 0) {
    await accountStore.fetchUserAccounts()
  }
})

const selectedAccountId = ref<string | undefined>(undefined)

watch(() => accountStore.accounts, (accounts) => {
  if (!selectedAccountId.value && accounts.length > 0) {
    selectedAccountId.value = accounts[0].public_id
  }
}, {immediate: true})

const accountOptions = computed<SelectOption[]>(() => accountStore.accounts.map((a) => ({
  value: a.public_id,
  label: a.label,
})))


// --- TRANSACTIONS ---------------------------------------------------------------------- //

const transactionStore = useTransactionStore()
const transactions = computed(() => transactionStore.transactions ?? [])
const unlinkTransactions = ref<TransactionOut[]>([])
const selectedTransactions = ref<string[]>([])

// Recalculate on closure
watch(() => props.modelValue, async (isOpen) => {
  if (!isOpen) return

  selectedTransactions.value = []
  unlinkTransactions.value = []

  if (mode.value === 'unlink' && props.group) {
    unlinkTransactions.value = await sharingStore.linkedTransactions(props.group)
  }

  await transactionStore.fetchUserTransactions(true)

  mode.value = 'link'
}, {immediate: true})

const toggleTransaction = (publicId: string) => {
  const index = selectedTransactions.value.indexOf(publicId)

  if (index === -1) {
    selectedTransactions.value.push(publicId)
  } else {
    selectedTransactions.value.splice(index, 1)
  }
}

const getDateKey = (date: Date | string): string => {
  const value = date instanceof Date ? date : new Date(date)

  return [
    value.getFullYear(),
    String(value.getMonth() + 1).padStart(2, '0'),
    String(value.getDate()).padStart(2, '0'),
  ].join('-')
}


watch(mode, async (newMode) => {
  if (newMode === 'unlink' && props.group) {
    unlinkTransactions.value = await sharingStore.linkedTransactions(props.group)
  }
}, {immediate: true})

const groupedTransactions = computed(() => {
  const groups = new Map<string, TransactionOut[]>()
  const txs = mode.value === 'link' ? transactions.value : unlinkTransactions.value

  for (const transaction of txs) {
    // An expense belongs to one group at most: only the ones not linked to any group can be linked.
    if ((transaction.sharing_group_public_id !== null || transaction.kind !== 'expense') && mode.value === 'link') {
      continue
    }

    const date = getDateKey(transaction.booked_on)

    if (!groups.has(date)) {
      groups.set(date, [])
    }

    groups.get(date)!.push(transaction)
  }

  return Array.from(groups, ([date, transactions]) => ({
    date,
    transactions,
  }))
})

const formatTransactionGroupDate = (date: string) => {
  const [year, month, day] = date.split('-').map(Number)

  const value = new Date(year, month - 1, day)
  const today = new Date()
  const yesterday = new Date()

  today.setHours(0, 0, 0, 0)
  yesterday.setDate(yesterday.getDate() - 1)
  yesterday.setHours(0, 0, 0, 0)
  value.setHours(0, 0, 0, 0)

  if (value.getTime() === today.getTime()) {
    return "Today"
  }

  if (value.getTime() === yesterday.getTime()) {
    return "Yesterday"
  }

  return value.toLocaleDateString('en-US', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  })
}

const getTransactionSign = (tx: TransactionOut): '+' | '-' | '' => {
  if (tx.kind === 'income') return '+'
  if (tx.kind === 'expense') return '-'

  if (tx.kind === 'transfer') {
    return tx.counterparty_account?.public_id !== selectedAccountId.value ? '-' : '+'
  }

  return ''
}
</script>

<template>
  <BaseModal
      :model-value="modelValue"
      @update:model-value="(v) => emit('update:modelValue', v)"
      :title="`${mode === 'link' ? 'Link' : 'Unlink'} transactions to ${group?.name ?? 'unknown'}`"
      max-width="max-w-2xl"
  >
    <template v-if="group">
      <div class="flex flex-col gap-3">
        <div class="flex">
          <SlidingTabs :items="[{id: 'link', label: 'Link'}, {id: 'unlink', label: 'Unlink'}]"
                       v-model="mode"
                       @update:model-value="switchMode"
                       emptyLabel="No matching mode"/>
        </div>
        <div class="flex flex-col gap-2">
          <p class="text-sm text-zinc-500 dark:text-zinc-400">
            {{
              mode === 'link'
                  ? 'Choose transactions you want to link to this group.'
                  : 'Choose transactions you want to unlink from this group. (Only yours are displayed)'
            }}
          </p>
          <AppSelect v-if="mode === 'link'"
                     v-model="selectedAccountId as string"
                     :options="accountOptions"
                     placeholder="Choose account"
          />
        </div>
        <div
            ref="scrollContainer"
            class="flex-1 min-h-196 overflow-y-auto custom-scrollbar rounded-2xl border border-zinc-200
           dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-3 lg:p-6">
          <template v-for="dateGroup in groupedTransactions"
                    :key="dateGroup.date">
            <!-- Date heading -->
            <div class="flex items-center gap-4 px-2 pt-4 pb-2 first:pt-0">
              <span
                  class="text-xs font-semibold uppercase tracking-wider text-zinc-400 dark:text-zinc-500 whitespace-nowrap">
                {{ formatTransactionGroupDate(dateGroup.date) }}
              </span>
              <div class="h-px flex-1 bg-zinc-100 dark:bg-white/5"/>
            </div>

            <!-- Transactions -->
            <div class="flex flex-col">
              <div @click="toggleTransaction(tx.public_id)"
                   v-for="tx in dateGroup.transactions"
                   :key="tx.public_id"
                   class="flex items-center justify-between py-3 px-6 duration-100 transition
                           border-b border-zinc-100 dark:border-white/5 last:border-0
                           cursor-pointer bg-linear-to-r"
                   :class="[
                      tx.kind === 'income'
                      ? 'hover:bg-[linear-gradient(to_right,transparent_0%,var(--color-emerald-50)_5%,var(--color-emerald-50)_95%,transparent_100%)] dark:hover:bg-[linear-gradient(to_right,transparent_0%,color-mix(in_oklab,var(--color-emerald-900)_20%,transparent)_5%,color-mix(in_oklab,var(--color-emerald-900)_20%,transparent)_95%,transparent_100%)]'
                      : 'hover:bg-[linear-gradient(to_right,transparent_0%,var(--color-orange-50)_5%,var(--color-orange-50)_95%,transparent_100%)] dark:hover:bg-[linear-gradient(to_right,transparent_0%,color-mix(in_oklab,var(--color-orange-900)_20%,transparent)_5%,color-mix(in_oklab,var(--color-orange-900)_20%,transparent)_95%,transparent_100%)]',
                      selectedTransactions.includes(tx.public_id)
                      ? tx.kind === 'income'
                        ? 'bg-emerald-200 dark:bg-emerald-800/30 rounded-xl'
                        : 'bg-orange-300 dark:bg-orange-800/30 rounded-xl'
                      : ''
                    ]">
                <div class="flex items-center gap-3">
                  <LucideDynamicIcon v-if="tx.kind !== 'transfer' && tx.category?.icon?.src"
                                     :name="tx.category?.icon?.src"
                                     :size="24"
                                     :class-name="tx.kind === 'income' ? 'text-emerald-500' : 'text-orange-700'"
                  />
                  <ArrowLeftRight v-else :size="24" class="text-sky-600"/>

                  <div class="flex flex-col">
                    <span class="text-sm text-zinc-900 dark:text-white">{{ tx.label }}</span>

                    <span v-if="tx.category" class="text-xs text-zinc-500 dark:text-zinc-500">
                      {{ tx.category.name }}
                    </span>
                    <span
                        v-else-if="tx.kind === 'transfer' && tx.counterparty_account?.public_id !== selectedAccountId"
                        class="text-xs text-zinc-500 dark:text-zinc-500">
                  Transferred to  {{ tx.counterparty_account?.label }}
                </span>
                    <span
                        v-else-if="tx.kind === 'transfer' && tx.counterparty_account?.public_id === selectedAccountId"
                        class="text-xs text-zinc-500 dark:text-zinc-500">
                      Transferred from {{ tx.account?.label }}
                    </span>
                  </div>
                  <span v-if="tx.recurring_transaction"
                        class="rounded-full bg-sky-100 px-2 py-0.5 text-[12px] font-medium text-sky-700 dark:bg-sky-500/15 dark:text-sky-300">
                    {{ tx.recurring_transaction.label }}
                  </span>
                </div>

                <span class="font-mono text-sm tabular-nums"
                      :class="tx.kind === 'income' ? 'text-emerald-500 dark:text-emerald-400' : 'text-zinc-900 dark:text-white'">
                  {{ getTransactionSign(tx) }}{{
                    Math.abs(tx.amount).toLocaleString(getLocale(), {style: 'currency', currency: tx.currency})
                  }}
                </span>
              </div>
            </div>
          </template>

          <div ref="loadMoreTrigger" class="h-1" aria-hidden="true"/>

          <p v-if="groupedTransactions.length === 0"
             class="text-sm text-zinc-500 dark:text-zinc-400 text-center py-8">
            {{
              mode === 'link'
                  ? 'No transactions to link in this account.'
                  : 'No transactions to unlink from this group.'
            }}
          </p>
        </div>
      </div>
    </template>
    <div v-else>
      <p class="text-sm text-zinc-500 dark:text-zinc-400 text-center py-8">
        Cannot find sharing group.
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
              :disabled="!isValid"
              @click="submit"
              class="text-sm font-medium px-4 py-2 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900
                   disabled:opacity-30 disabled:cursor-not-allowed hover:opacity-90 transition"
          >
            {{
              mode === 'link'
                  ? 'Add to group'
                  : 'Remove from group'
            }}
          </button>
        </div>
      </div>
    </template>
  </BaseModal>
</template>