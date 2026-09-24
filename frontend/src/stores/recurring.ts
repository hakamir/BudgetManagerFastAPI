import {defineStore} from "pinia";
import {ref} from "vue";
import {
  type RecurringTransaction,
  type RecurringTransactionCreate,
  type RecurringTransactionStructuralUpdate,
  type RecurringRevision,
  type RecurringRevisionCreate,
  type RecurringRevisionCorrect,
  userRecurringTransactionRequest,
  createUserRecurringTransactionRequest,
  deleteUserRecurringTransactionRequest,
  updateUserRecurringStructuralRequest,
  userRecurringRevisionRequest,
  createUserRecurringRevisionRequest,
  correctUserRecurringRevisionRequest,
  deleteUserRecurringRevisionRequest,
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
  const isMutatingRevision = ref(false)

  const mapRecurringTransaction = (item: RecurringTransaction): RecurringTransactionView => {
    const {postings, ...transaction} = item

    const categoryPosting = postings.find(p => p.category_public_id !== null)
    const accountPostings = postings.filter(p => p.account_public_id !== null)

    return {
      ...transaction,
      category: categoryPosting?.category_public_id ? {
        public_id: categoryPosting.category_public_id,
        name: categoryPosting.category_name ?? '',
        amount: categoryPosting.amount,
        icon: categoryPosting.icon ?? null,
      } : null,
      accounts: accountPostings.flatMap(p =>
        p.account_public_id ? [{public_id: p.account_public_id, amount: p.amount}] : []
      ),
    }
  }

  // Replace a single item in-place after a mutation, without refetching the whole list.
  const patchLocalItem = (updated: RecurringTransaction) => {
    const mapped = mapRecurringTransaction(updated)
    const index = recurring.value.findIndex(r => r.public_id === mapped.public_id)
    if (index !== -1) recurring.value[index] = mapped
    return mapped
  }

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
      recurring.value.push(...items.map(mapRecurringTransaction));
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

  // --- Structural update: label/category/account/frequency/end, never the amount ---
  const updateRecurringStructural = async (publicId: string, payload: RecurringTransactionStructuralUpdate) => {
    const res = await updateUserRecurringStructuralRequest(publicId, payload, getLocale())
    const mapped = patchLocalItem(res.data)
    await useAccountStore().fetchUserAccounts()
    return mapped
  }

  const deleteRecurring = async (publicId: string, delete_transactions: boolean = false) => {
    await deleteUserRecurringTransactionRequest(publicId, delete_transactions)
    recurring.value = recurring.value.filter(r => r.public_id !== publicId)
    recurringTotal.value = Math.max(0, recurringTotal.value - 1)
    await useAccountStore().fetchUserAccounts()
  }

  // --- Revisions ---

  const createRevision = async (publicId: string, payload: RecurringRevisionCreate) => {
    isMutatingRevision.value = true
    try {
      const res = await createUserRecurringRevisionRequest(publicId, payload, getLocale())
      const mapped = patchLocalItem(res.data)
      await Promise.all([
        fetchRecurringRevisionList(publicId),
        useAccountStore().fetchUserAccounts(),
      ])
      return mapped
    } finally {
      isMutatingRevision.value = false
    }
  }

  const correctRevision = async (publicId: string, revisionId: string, payload: RecurringRevisionCorrect) => {
    isMutatingRevision.value = true
    try {
      const res = await correctUserRecurringRevisionRequest(publicId, revisionId, payload, getLocale())
      const mapped = patchLocalItem(res.data)
      await Promise.all([
        fetchRecurringRevisionList(publicId),
        useAccountStore().fetchUserAccounts(),
      ])
      return mapped
    } finally {
      isMutatingRevision.value = false
    }
  }

  const deleteRevision = async (publicId: string, revisionId: string) => {
    isMutatingRevision.value = true
    try {
      const res = await deleteUserRecurringRevisionRequest(publicId, revisionId, getLocale())
      const mapped = patchLocalItem(res.data)
      await Promise.all([
        fetchRecurringRevisionList(publicId),
        useAccountStore().fetchUserAccounts(),
      ])
      return mapped
    } finally {
      isMutatingRevision.value = false
    }
  }

  return {
    recurring,
    recurringRevision,
    recurringTotal,
    isLoadingRecurring,
    isCreatingRecurring,
    isMutatingRevision,
    nextRunFrom,
    nextRunTo,
    accountPublicId,
    fetchRecurringList,
    createRecurring,
    updateRecurringStructural,
    deleteRecurring,
    fetchRecurringRevisionList,
    createRevision,
    correctRevision,
    deleteRevision,
    setCategoryGroupFilter,
    setAccountFilter,
    setRunFilter,
  }
});
export default useRecurringStore