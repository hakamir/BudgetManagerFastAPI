<script setup lang="ts">
import {computed, nextTick, onMounted, onUnmounted, ref, watch} from 'vue'
import {useTransactionStore} from "@stores/transaction.ts"
import {useCategoryStore} from "@stores/category.ts"
import type {CategoryGroupsWithCategoriesByTransactionType} from "@api/category.ts";
import LucideDynamicIcon from "@components/LucideDynamicIcon.vue";
import type {Transaction, TransactionUpdate} from "@api/transaction.ts";
import TransactionDetailModal from "@views/dashboard/components/transactions/TransactionDetailModal.vue";
import DayCalendar from "@components/calendar/DayCalendar.vue";
import {useAccountStore} from "@stores/account.ts";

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

  // Wait for the DOM to be rendered before calculating the position
  // of the active account indicator.
  await nextTick(updateHighlight)

  /**
   * Observe changes to the account tabs container dimensions.
   *
   * Tab dimensions may change when the window is resized, when a font
   * finishes loading, or when the list of accounts changes.
   */
  resizeObserver = new ResizeObserver(() => updateHighlight())

  if (tabsContainer.value) resizeObserver.observe(tabsContainer.value)
})

onUnmounted(() => {
  // Disconnect observers to prevent memory leaks and callbacks
  // from running after the component has been destroyed.
  observer?.disconnect()
  resizeObserver?.disconnect()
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
const selected = ref<Transaction | null>(null)

/**
 * Controls whether the transaction detail modal is open.
 */
const detailModalOpen = ref(false)

/**
 * Selects a transaction and opens its detail modal.
 */
const selectTransaction = (transaction: Transaction) => {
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


// --- ACCOUNT TABS / ACTIVE HIGHLIGHT -------------------------------------------------- //

/**
 * Container holding the account tabs.
 *
 * Used as the target of the ResizeObserver.
 */
const tabsContainer = ref<HTMLElement | null>(null)

/**
 * DOM references for each account tab, indexed by account public ID.
 *
 * These references are used to position the active account indicator.
 */
const tabRefs = ref<Record<string, HTMLElement | null>>({})

/**
 * Stores the DOM reference of an account tab.
 *
 * Used from the template through a function ref.
 */
const setTabRef = (id: string, el: Element | null) => {
  tabRefs.value[id] = el as HTMLElement | null
}

/**
 * Dynamic style of the active account indicator.
 *
 * `transform` controls its horizontal position,
 * `width` controls its width,
 * `opacity` controls its visibility.
 */
const highlightStyle = ref({transform: 'translateX(0px)', width: '0px', opacity: 0})

/**
 * Recalculates the position and width of the active account indicator
 * based on the currently selected account tab.
 *
 * If the tab is not yet available in the DOM, the indicator is hidden.
 */
const updateHighlight = () => {
  const el = selectedAccountId.value ? tabRefs.value[selectedAccountId.value] : null
  if (!el) {
    highlightStyle.value = {...highlightStyle.value, opacity: 0}
    return
  }
  highlightStyle.value = {
    transform: `translateX(${el.offsetLeft}px)`,
    width: `${el.offsetWidth}px`,
    opacity: 1,
  }
}

/**
 * Recalculates the active indicator after the selected account changes.
 *
 * nextTick is required because the DOM must be updated before
 * the tab dimensions can be measured correctly.
 */
watch(selectedAccountId, () => nextTick(updateHighlight))

/**
 * Recalculates the active indicator when the account list changes,
 * for example, when accounts are added or removed.
 */
watch(accounts, () => nextTick(updateHighlight))

/**
 * Observes changes to the account tabs container dimensions.
 *
 * This allows the active indicator to be repositioned when tab widths
 * or positions change without the selected account changing.
 */
let resizeObserver: ResizeObserver | null = null

/**
 * Selects an account and applies the corresponding transaction filter.
 */
const selectAccount = async (publicId: string) => {
  selectedAccountId.value = publicId
  await transactionStore.setAccountFilter(publicId)
}

</script>

<template>
  <div class="flex flex-col h-full min-h-0 gap-4">

    <!-- Header -->
    <div class="flex items-start flex-wrap gap-4 pb-8">


      <div class="flex items-center gap-2">
        <h1 class="font-display text-2xl font-semibold text-zinc-900 dark:text-white">
          Accounts
        </h1>

        <!-- Account tabs -->
        <div ref="tabsContainer"
             class="relative flex items-center gap-1 p-1 rounded-full bg-zinc-100 dark:bg-white/5 overflow-x-auto">

          <!-- Sliding pill: positioned under the buttons, transform/width transition -->
          <div
              class="absolute top-1 left-0 h-[calc(100%-0.5rem)] rounded-full bg-blue-600 dark:bg-blue-800 shadow-sm
             transition-[transform,width] duration-300 ease-out"
              :style="highlightStyle"
          />

          <button
              v-for="account in accounts"
              :key="account.public_id"
              :ref="(el) => setTabRef(account.public_id, el as Element | null)"
              type="button"
              @click="selectAccount(account.public_id)"
              class="relative z-10 flex items-center gap-2 px-3.5 py-1.5 rounded-full text-sm font-medium
             whitespace-nowrap transition-colors duration-200"
              :class="
        selectedAccountId === account.public_id
          ? 'text-white'
          : 'text-zinc-500 dark:text-zinc-400 hover:text-zinc-700 dark:hover:text-zinc-200'
      "
          >
            {{ account.label }}
          </button>

          <p v-if="accounts.length === 0" class="text-xs text-zinc-400 px-3 py-1.5">
            No accounts
          </p>
        </div>

        <Transition
            enter-active-class="transition duration-150 ease-out"
            enter-from-class="opacity-0 scale-95"
            enter-to-class="opacity-100 scale-100"
            leave-active-class="transition duration-100 ease-in"
            leave-from-class="opacity-100 scale-100"
            leave-to-class="opacity-0 scale-95"
        >
          <button
              v-if="activeFilterCount > 0"
              type="button"
              @click="clearFilters"
              class="flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded-full
                   bg-zinc-900  text-white
                   hover:opacity-80 transition"
          >
            {{ activeFilterCount }} active{{ activeFilterCount > 1 ? 's' : '' }}
            <LucideDynamicIcon name="x" :size="12"/>
          </button>
        </Transition>
      </div>
    </div>


    <!-- Category chips: single fluid row -->
    <div class="flex flex-col relative group gap-1">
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
        class="flex-1 min-h-0 overflow-y-auto custom-scrollbar rounded-2xl border border-zinc-200 dark:border-white/10
             bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-1"
    >
      <div
          v-for="tx in transactions"
          :key="tx.public_id"
          @click="selectTransaction(tx)"
          class="flex items-center justify-between py-3 px-6 duration-100 transition border-b border-zinc-100
          dark:border-white/5 last:border-0 cursor-pointer bg-linear-to-r"
          :class="tx.kind === 'income'
          ? 'hover:bg-[linear-gradient(to_right,transparent_0%,var(--color-emerald-50)_5%,var(--color-emerald-50)_95%,transparent_100%)] dark:hover:bg-[linear-gradient(to_right,transparent_0%,color-mix(in_oklab,var(--color-emerald-900)_20%,transparent)_5%,color-mix(in_oklab,var(--color-emerald-900)_20%,transparent)_95%,transparent_100%)]'
          : 'hover:bg-[linear-gradient(to_right,transparent_0%,var(--color-orange-50)_5%,var(--color-orange-50)_95%,transparent_100%)] dark:hover:bg-[linear-gradient(to_right,transparent_0%,color-mix(in_oklab,var(--color-orange-900)_20%,transparent)_5%,color-mix(in_oklab,var(--color-orange-900)_20%,transparent)_95%,transparent_100%)]'"
      >
        <div class="flex items-center gap-3">
          <LucideDynamicIcon
              :name="tx.category?.icon?.src"
              :size="24"
              :class-name="tx.kind === 'income' ? 'text-emerald-500' : 'text-orange-700'"
          />

          <div class="flex flex-col">
            <span class="text-sm text-zinc-900 dark:text-white">{{ tx.label }}</span>
            <span class="text-xs text-zinc-500 dark:text-zinc-500">
              {{ tx.category?.name }} · {{ `${new Date(tx.booked_on).toDateString()}` }} ·
            </span>
          </div>
        </div>

        <span class="font-mono text-sm tabular-nums"
              :class="tx.kind === 'income' ? 'text-emerald-500 dark:text-emerald-400' : 'text-zinc-900 dark:text-white'"
        >
          {{ tx.kind === 'income' ? '+' : '-' }}{{
            Math.abs(tx.amount).toLocaleString('en-US', {style: 'currency', currency: tx.currency})
          }}
        </span>
      </div>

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