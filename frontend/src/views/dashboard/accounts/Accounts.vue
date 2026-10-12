<script setup lang="ts">
import {computed, onMounted, onUnmounted, ref, watch} from 'vue'
import {useTransactionStore} from "@stores/transaction.ts"
import {useCategoryStore} from "@stores/category.ts"
import type {CategoryGroupsWithCategoriesByTransactionType} from "@api/category.ts";
import LucideDynamicIcon from "@components/icons/LucideDynamicIcon.vue";
import {X, ArrowLeftRight} from "@lucide/vue";
import type {TransactionOut, TransactionUpdate} from "@api/transaction.ts";
import TransactionDetailModal from "@views/dashboard/accounts/components/TransactionDetailModal.vue";
import DayCalendar from "@components/calendar/DayCalendar.vue";
import {useAccountStore} from "@stores/account.ts";
import SlidingTabs from "@components/inputs/SlidingTabs.vue";
import MobileCategoryFilter from "@components/inputs/MobileCategoryFilter.vue";
import {getLocale} from "@utils/locale.ts";

const transactionStore = useTransactionStore()
const categoryStore = useCategoryStore()
const accountStore = useAccountStore()


// --- INFINITE SCROLL ----------------------------------------------------------------- //

/**
 * Sentinel element placed at the bottom of the transaction list.
 *
 * When this element enters the visible area of the scroll container,
 * the IntersectionObserver triggers the loading of additional transactions.
 */
const loadMoreTrigger = ref<HTMLElement | null>(null)

/**
 * Observer used to detect when the user reaches the bottom of the list.
 *
 * Stored in a variable so it can be properly disconnected when
 * the component is unmounted.
 */
let observer: IntersectionObserver | null = null

/**
 * Scrollable container containing the transaction list.
 *
 * This element is used as the IntersectionObserver root instead
 * of the browser viewport.
 */
const scrollContainer = ref<HTMLElement | null>(null)


// --- LIFECYCLE / INITIALIZATION ------------------------------------------------------- //

onMounted(async () => {
  // Accounts must be loaded first, so the transaction filter can
  // be initialized with the first available account.
  // Without this, all transactions from all accounts will appear on the list
  await accountStore.fetchUserAccounts()
  if (accountStore.accounts.length > 0) {
    await transactionStore.setAccountFilter(accountStore.accounts[0].public_id)
  }
  // Categories are required for both display and transaction filtering.
  await categoryStore.fetchCategoryTree()

  /**
   * Observe the sentinel placed at the bottom of the transaction list.
   *
   * rootMargin triggers the loading before the user actually reaches
   * the bottom of the list, avoiding a visible loading delay.
   */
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
  // Disconnect observer to prevent memory leaks and callbacks
  // from running after the component has been destroyed.
  observer?.disconnect()
})


// --- CATEGORY FILTER ----------------------------------------------------------------- //

/**
 * Currently selected category groups.
 *
 * The Set contains the public_id of each selected category group.
 */
const categoryFilter = ref<Set<string>>(new Set())

/**
 * List of currently displayed transactions.
 *
 * The store remains the source of truth; the fallback protects
 * the template against a possible nullish value.
 */
const transactions = computed(() => transactionStore.transactions ?? [])

/**
 * Complete category tree, organized by transaction type (income, expense).
 */
const categories = computed(() => categoryStore.getAllCategories() as CategoryGroupsWithCategoriesByTransactionType)

/**
 * Number of currently active category filters.
 *
 * Used to display the number of applied filters in the interface.
 */
const activeFilterCount = computed(() => categoryFilter.value.size)

/**
 * Toggles a category group in the current filter.
 *
 * The Set is recreated to ensure proper Vue reactivity.
 * The actual transaction filtering is then delegated to the store.
 *
 * Batch selection is possible if groupId === "income" or "expense"
 * Meaning selecting all corresponding groups from those types. Clicking
 * Again on the batch selector deselects all if all categories were selected.
 */
const toggleCategoryFilter = async (groupId: string) => {
  if (groupId === "income") {
    const incomeIds = visibleIncome.value.map(group => group.public_id)
    const next = new Set(categoryFilter.value)
    const allSelected = incomeIds.every(id => next.has(id))
    incomeIds.forEach(id => {
      allSelected ? next.delete(id) : next.add(id)
    })
    categoryFilter.value = next
    await transactionStore.setCategoryGroupFilter([...next])
  } else if (groupId === "expense") {
    const expenseIds = visibleExpense.value.map(group => group.public_id)
    const next = new Set(categoryFilter.value)

    const allSelected = expenseIds.every(id => next.has(id))

    expenseIds.forEach(id => {
      allSelected ? next.delete(id) : next.add(id)
    })

    categoryFilter.value = next
    await transactionStore.setCategoryGroupFilter([...next])
  } else {
    const next = new Set(categoryFilter.value)
    next.has(groupId) ? next.delete(groupId) : next.add(groupId)
    categoryFilter.value = next
    await transactionStore.setCategoryGroupFilter([...next])
  }
}

/**
 * Clears all currently applied category filters.
 */
const clearFilters = async () => {
  categoryFilter.value = new Set()
  await transactionStore.setCategoryGroupFilter([])
}

/**
 * Category groups available for expenses.
 */
const visibleExpense = computed(() => categories.value.expense)

/**
 * Category groups available for income.
 */
const visibleIncome = computed(() => categories.value.income)


// --- TRANSACTION UPDATE LOGIC (MODAL) ------------------------------------------------- //

/**
 * Currently selected transaction.
 *
 * null when no transaction is selected.
 */
const selected = ref<TransactionOut | null>(null)

/**
 * Controls whether the transaction detail modal is open.
 */
const detailModalOpen = ref(false)

/**
 * Selects a transaction and opens its detail modal.
 */
const selectTransaction = (transaction: TransactionOut) => {
  selected.value = transaction
  detailModalOpen.value = true
}

/**
 * Passes a transaction update request to the transaction store.
 */
const handleUpdate = (publicId: string, payload: TransactionUpdate) => {
  transactionStore.updateUserTransaction(publicId, payload)
}

/**
 * Passes a transaction deletion request to the transaction store.
 */
const handleDelete = (publicId: string) => {
  transactionStore.deleteUserTransaction(publicId)
}

/**
 * Reloads transactions when the displayed date range changes.
 *
 * The `true` argument tells the store to reset pagination before
 * fetching the transactions for the new date range.
 */
const onDateRangeChange = () => {
  transactionStore.fetchUserTransactions(true)
}


// --- ACCOUNT -------------------------------------------------------------------------- //

/**
 * List of available user accounts.
 */
const accounts = computed(() => accountStore.accounts ?? [])

/**
 * Public ID of the currently selected account.
 */
const selectedAccountId = ref<string | undefined>(undefined)

/**
 * Account matching the currently selected account ID.
 *
 * Returns undefined when no account is selected or when the selected
 * account cannot be found in the current account list.
 */
const selectedAccount = computed(() =>
    accounts.value.find(account => account.public_id === selectedAccountId.value)
)

/**
 * Automatically selects the first available account when no account
 * has been selected yet.
 */
watch(
    accounts,
    (list) => {
      if (!selectedAccountId.value && list.length > 0) {
        selectedAccountId.value = list[0].public_id
      }
    },
    {immediate: true},
)

/**
 * Selects an account and applies the corresponding transaction filter.
 */
const selectAccount = async (publicId: string) => {
  selectedAccountId.value = publicId
  await transactionStore.setAccountFilter(publicId)
}

const getDateKey = (date: Date | string): string => {
  const value = date instanceof Date ? date : new Date(date)

  return [
    value.getFullYear(),
    String(value.getMonth() + 1).padStart(2, '0'),
    String(value.getDate()).padStart(2, '0'),
  ].join('-')
}

/**
 * Transactions grouped by booking date.
 *
 * The transaction store remains the source of truth. This computed
 * property only changes the way transactions are presented.
 */
const groupedTransactions = computed(() => {
  const groups = new Map<string, TransactionOut[]>()

  for (const transaction of transactions.value) {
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

/**
 * Formats a transaction date for the date group header.
 *
 * Uses the date portion directly to avoid timezone-related shifts.
 */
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
  <div class="flex flex-col h-full min-h-0 gap-4">

    <!-- Header -->
    <div class="flex items-start justify-center lg:justify-start flex-wrap gap-4 pb-8">


      <div class="flex flex-col sm:flex-row items-center gap-2">
        <h1 class="font-display text-2xl font-semibold text-zinc-900 dark:text-white">
          Accounts
        </h1>

        <!-- Account tabs -->
        <SlidingTabs :items="accounts.map(a => ({ id: a.public_id, label: a.label }))"
                     :model-value="selectedAccountId"
                     @update:model-value="selectAccount"
                     empty-label="No accounts"
        />

        <Transition
            enter-active-class="transition duration-150 ease-out"
            enter-from-class="opacity-0 scale-95"
            enter-to-class="opacity-100 scale-100"
            leave-active-class="transition duration-100 ease-in"
            leave-from-class="opacity-100 scale-100"
            leave-to-class="opacity-0 scale-95"
        >
          <div class="hidden lg:flex items-center">
            <button
                v-if="activeFilterCount > 0"
                type="button"
                @click="clearFilters"
                class="flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded-full
                   bg-zinc-900  text-white
                   hover:opacity-80 transition"
            >
              {{ activeFilterCount }} active{{ activeFilterCount > 1 ? 's' : '' }}
              <X :size="12"/>
            </button>
          </div>
        </Transition>
      </div>
    </div>


    <div class="lg:hidden">
      <MobileCategoryFilter
          :expense="visibleExpense"
          :income="visibleIncome"
          :model-value="categoryFilter"
          @toggle="toggleCategoryFilter"
          @clear="clearFilters"
      />
    </div>

    <!-- Category chips: single fluid row -->
    <div class="hidden lg:flex flex-col relative group gap-1">
      <div v-if="visibleExpense.length" class="group relative flex items-center gap-2 flex-wrap">
        <button
            @click="toggleCategoryFilter('expense')"
            class="block text-sm uppercase text-zinc-400/70 select-none px-2 py-1 rounded-3xl
            hover:text-zinc-200 transition hover:bg-zinc-800">
          Expense
        </button>
        <span class="w-px h-4 bg-zinc-200 dark:bg-white/10 mx-1"/>
        <button
            v-for="group in visibleExpense"
            :key="group.public_id"
            type="button"
            @click="toggleCategoryFilter(group.public_id)"
            class="flex items-center gap-1.5 pl-2 pr-3 py-1.5 rounded-full text-xs font-medium
               border transition-all duration-150"
            :class="
          categoryFilter.has(group.public_id)
            ? 'border-orange-500/40 bg-orange-500/10 text-orange-700 dark:text-orange-300 ring-1 ring-orange-500/20'
            : 'border-zinc-200 dark:border-white/10 bg-white dark:bg-white/5 text-zinc-600 dark:text-zinc-400 ' +
             'hover:bg-orange-100 hover:border-orange-300 dark:hover:bg-orange-800/20 dark:hover:border-orange-800/70'
        "
        >
          <LucideDynamicIcon
              :name="group.icon?.src"
              :size="14"
              :class-name="categoryFilter.has(group.public_id) ? 'text-orange-600' : 'text-zinc-400'"
          />
          {{ group.name }}
        </button>
      </div>

      <div v-if="visibleIncome.length" class="group relative flex items-center gap-2 flex-wrap">
        <button
            @click="toggleCategoryFilter('income')"
            class="block text-sm uppercase text-zinc-400/70 select-none px-2 py-1 rounded-3xl
            hover:text-zinc-200 transition hover:bg-zinc-800">
          Income
        </button>
        <span class="w-px h-4 bg-zinc-200 dark:bg-white/10 mx-1"/>
        <button
            v-for="group in visibleIncome"
            :key="group.public_id"
            type="button"
            @click="toggleCategoryFilter(group.public_id)"
            class="flex items-center gap-1.5 pl-2 pr-3 py-1.5 rounded-full text-xs font-medium
               border transition-all duration-150"
            :class="
          categoryFilter.has(group.public_id)
            ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 ring-1 ring-emerald-500/20'
            : 'border-zinc-200 dark:border-white/10 bg-white dark:bg-white/5 text-zinc-600 dark:text-zinc-400 ' +
             'hover:bg-emerald-100 hover:border-emerald-300 dark:hover:bg-emerald-800/20 dark:hover:border-emerald-800/70'
        "
        >
          <LucideDynamicIcon
              :name="group.icon?.src"
              :size="14"
              :class-name="categoryFilter.has(group.public_id) ? 'text-emerald-600' : 'text-zinc-400'"
          />
          {{ group.name }}
        </button>
      </div>
    </div>
    <div class="group relative flex items-center gap-2 flex-wrap">
      <span class="block text-sm uppercase text-zinc-400/70 select-none w-14">Dates</span>
      <span class="w-px h-4 bg-zinc-200 dark:bg-white/10 mx-1"/>
      <DayCalendar :range="true"
                   v-model:booked-from="transactionStore.bookedFrom"
                   v-model:booked-to="transactionStore.bookedTo"
                   @change="onDateRangeChange"
                   :close-on-select="false"
                   width="12rem"
      />
    </div>

    <div v-if="selectedAccount" class="flex items-center gap-8">
      <span class="block text-sm uppercase text-zinc-400/70 select-none w-14">Balance</span>
      <span class="text-lg font-semibold tabular-nums text-zinc-900 dark:text-white"
            :class="selectedAccount.balance < 0 ? 'text-red-500' : 'text-emerald-700'">
        {{ selectedAccount.balance.toLocaleString('fr-FR', {style: 'currency', currency: selectedAccount.currency}) }}
      </span>
    </div>

    <div class="flex items-center mt-4">
        <span v-if="transactionStore.transactionTotal > 0"
              class="text-md uppercase text-zinc-400 select-none">
          {{ transactionStore.transactionTotal }} transactions
        </span>
    </div>

    <!-- Transactions -->
    <div
        ref="scrollContainer"
        class="flex-1 min-h-196 overflow-y-auto custom-scrollbar rounded-2xl border border-zinc-200
           dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-3 lg:p-6">
      <template v-for="group in groupedTransactions"
                :key="group.date">
        <!-- Date group -->
        <div class="flex items-center gap-4 px-2 pt-4 pb-2 first:pt-0">
          <span
              class="text-xs font-semibold uppercase tracking-wider text-zinc-400 dark:text-zinc-500 whitespace-nowrap">
            {{ formatTransactionGroupDate(group.date) }}
          </span>
          <div class="h-px flex-1 bg-zinc-100 dark:bg-white/5"/>
        </div>

        <!-- Transactions -->
        <div class="flex flex-col">
          <div
              v-for="tx in group.transactions"
              :key="tx.public_id"
              @click="selectTransaction(tx)"
              class="flex items-center justify-between py-3 px-6 duration-100 transition
                 border-b border-zinc-100 dark:border-white/5 last:border-0
                 cursor-pointer bg-linear-to-r"
              :class="tx.kind === 'income'
              ? 'hover:bg-[linear-gradient(to_right,transparent_0%,var(--color-emerald-50)_5%,var(--color-emerald-50)_95%,transparent_100%)] dark:hover:bg-[linear-gradient(to_right,transparent_0%,color-mix(in_oklab,var(--color-emerald-900)_20%,transparent)_5%,color-mix(in_oklab,var(--color-emerald-900)_20%,transparent)_95%,transparent_100%)]'
            : 'hover:bg-[linear-gradient(to_right,transparent_0%,var(--color-orange-50)_5%,var(--color-orange-50)_95%,transparent_100%)] dark:hover:bg-[linear-gradient(to_right,transparent_0%,color-mix(in_oklab,var(--color-orange-900)_20%,transparent)_5%,color-mix(in_oklab,var(--color-orange-900)_20%,transparent)_95%,transparent_100%)]'"
          >
            <div class="flex items-center gap-3">
              <LucideDynamicIcon v-if="tx.kind !== 'transfer' && tx.category?.icon?.src"
                  :name="tx.category?.icon?.src"
                  :size="24"
                  :class-name="tx.kind === 'income' ? 'text-emerald-500' : 'text-orange-700'"
              />
              <ArrowLeftRight v-else :size="24" class="text-sky-600"/>

              <div class="flex flex-col">
                <span class="text-sm text-zinc-900 dark:text-white">{{ tx.label }}</span>

                <span v-if="tx.category" class="text-xs text-zinc-500 dark:text-zinc-500">{{ tx.category.name }}</span>
                <span v-else-if="tx.kind === 'transfer' && tx.counterparty_account?.public_id !== selectedAccountId"
                      class="text-xs text-zinc-500 dark:text-zinc-500">
                  Transferred to  {{ tx.counterparty_account?.label }}
                </span>
                <span v-else-if="tx.kind === 'transfer' && tx.counterparty_account?.public_id === selectedAccountId"
                      class="text-xs text-zinc-500 dark:text-zinc-500">Transferred from {{ tx.account?.label }}</span>
              </div>
              <span v-if="tx.recurring_transaction"
                    class="rounded-full bg-sky-100 px-2 py-0.5 text-[12px] font-medium text-sky-700 dark:bg-sky-500/15 dark:text-sky-300">
                {{ tx.recurring_transaction.label }}
              </span>
            </div>

            <span class="font-mono text-sm tabular-nums"
                  :class="tx.kind === 'income' ? 'text-emerald-500 dark:text-emerald-400' : 'text-zinc-900 dark:text-white'"
            >
              {{ getTransactionSign(tx) }}{{
                Math.abs(tx.amount).toLocaleString(getLocale(), {style: 'currency', currency: tx.currency})
              }}
            </span>
          </div>
        </div>
      </template>

      <div ref="loadMoreTrigger" class="h-1" aria-hidden="true"/>

      <p v-if="transactions.length === 0" class="text-sm text-zinc-500 dark:text-zinc-400 text-center py-8">
        No transactions matching this filter.
      </p>
    </div>

    <!-- Update transaction Modal -->
    <TransactionDetailModal v-model="detailModalOpen"
                            :transaction="selected"
                            :categories="categories"
                            @update="handleUpdate"
                            @delete="handleDelete"/>
  </div>

</template>

<style scoped>
</style>