import {defineStore} from "pinia";
import {ref} from "vue";
import {
  type RecurringTransaction,
  type RecurringTransactionCreate,
  userRecurringTransactionRequest,
  createUserRecurringTransactionRequest, deleteUserRecurringTransactionRequest, type RecurringTransactionUpdate,
  updateUserRecurringTransactionRequest, type RecurringRevision, userRecurringRevisionRequest,
} from "@api/recurring.ts";
import {getLocale} from "@utils/locale.ts";
import type {TransactionKind} from "@api/transaction.ts";
import type {Icon} from "@api/category.ts";
import {useAccountStore} from "@stores/account.ts";

export interface RecurringTransactionView
  extends Omit<RecurringTransaction, 'postings'> {
  category: {
    public_id: string
    name: string
    amount: string
    icon: Icon | null
  } | null

  accounts: {
    public_id: string
    amount: string
  }[]
}

const useRecurringStore = defineStore("recurring", () => {
  const recurring = ref<RecurringTransactionView[]>([]);
  const recurringRevision = ref<RecurringRevision[]>([]);
  const recurringLimit = 10
  const recurringOffset = ref(0)
  const recurringTotal = ref(0)
  const accountPublicId = ref<string | null>(null)
  const isActive = ref<boolean | null>(null)
  const kind = ref<TransactionKind | null>(null)
  const categoryGroupPublicIds = ref<string[] | null>(null)
  const nextRunFrom = ref<string | null>(null)
  const nextRunTo = ref<string | null>(null)
  const recurringLoaded = ref(false)
  const isLoadingRecurring = ref(false)
  const isCreatingRecurring = ref(false)

  const fetchRecurringList = async (reset: boolean = false) => {
    if (isLoadingRecurring.value) return
    if (reset) {
      recurringOffset.value = 0
      recurringTotal.value = 0
      recurring.value = []
      recurringLoaded.value = false
    }
    if (recurringLoaded.value && recurringOffset.value >= recurringTotal.value) return

    isLoadingRecurring.value = true

    try {
      const res = await userRecurringTransactionRequest({
        locale: getLocale(),
        limit: recurringLimit,
        offset: recurringOffset.value,
        accountId: accountPublicId.value,
        isActive: isActive.value,
        kind: kind.value,
        categoryGroupPublicIds: categoryGroupPublicIds.value,
        nextRunFrom: nextRunFrom.value,
        nextRunTo: nextRunTo.value,
      });
      const items = res.data.items || [];

      const mappedItems: RecurringTransactionView[] = items.map(item => mapRecurringTransaction(item))

      recurring.value.push(...mappedItems);
      recurringTotal.value = res.data.total;
      recurringOffset.value += items.length;
      recurringLoaded.value = true
    } finally {
      isLoadingRecurring.value = false
    }
  }

  const fetchRecurringRevisionList = async (publicId: string) => {
    try {
      const res = await userRecurringRevisionRequest(publicId);
      recurringRevision.value = res.data
    } catch (error) {
      console.error('Error fetching recurring revisions:', error);
    }
  }

  // Replace posting array with two arrays category and accounts
  // Category is null in case of transfer, account as always at least one value, two in case of transfer
  const mapRecurringTransaction = (
    item: RecurringTransaction
  ): RecurringTransactionView => {
    const {postings, ...transaction} = item

    const categoryPosting = postings.find(
      posting => posting.category_public_id !== null
    )

    const accountPostings = postings.filter(
      posting => posting.account_public_id !== null
    )

    return {
      ...transaction,

      category: categoryPosting?.category_public_id ? {
        public_id: categoryPosting.category_public_id,
        name: categoryPosting.category_name ?? '',
        amount: categoryPosting.amount,
        icon: categoryPosting.icon ?? null,
      } : null,

      accounts: accountPostings.flatMap(posting =>
        posting.account_public_id ? [{
          public_id: posting.account_public_id,
          amount: posting.amount,
        }] : []
      ),
    }
  }

  const setCategoryGroupFilter = async (groupIds: string[]) => {
    categoryGroupPublicIds.value = [...groupIds]
    await fetchRecurringList(true)
  }

  const setAccountFilter = async (accountId: string) => {
    accountPublicId.value = accountId
    await fetchRecurringList(true)
  }

  const setRunFilter = async (from: string | null, to: string | null) => {
    nextRunFrom.value = from
    nextRunTo.value = to
    await fetchRecurringList(true)
  }

  const createRecurring = async (payload: RecurringTransactionCreate) => {
    isCreatingRecurring.value = true
    try {
      const res = await createUserRecurringTransactionRequest(payload, getLocale())
      const mapped = mapRecurringTransaction(res.data)
      recurring.value.unshift(mapped)
      recurringTotal.value += 1
      return mapped
    } finally {
      isCreatingRecurring.value = false
    }
  }

  const updateRecurring = async (publicId: string, payload: RecurringTransactionUpdate) => {
    await updateUserRecurringTransactionRequest(publicId, payload, getLocale())
    await refreshAfterMutation()
  }

  const deleteRecurring = async (publicId: string, delete_transactions: boolean = false) => {
    await deleteUserRecurringTransactionRequest(publicId, delete_transactions)
    await refreshAfterMutation()
  }

  const refreshAfterMutation = () => Promise.all([
    fetchRecurringList(true),
    useAccountStore().fetchUserAccounts(),
  ])

  return {
    // Refs
    recurring,
    recurringRevision,
    recurringTotal,
    isLoadingRecurring,
    isCreatingRecurring,
    nextRunFrom,
    nextRunTo,
    accountPublicId,
    // CRUD
    fetchRecurringList,
    createRecurring,
    updateRecurring,
    deleteRecurring,
    fetchRecurringRevisionList,
    // Filters
    setCategoryGroupFilter,
    setAccountFilter,
    setRunFilter,
  }
});
export default useRecurringStore