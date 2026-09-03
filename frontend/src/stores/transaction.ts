import {defineStore} from "pinia";
import {ref} from "vue";
import {
    type Transaction,
    type TransactionCreate, type TransactionUpdate,
    userTransactionCreateRequest, userTransactionDeleteRequest,
    userTransactionRequest, userTransactionUpdateRequest
} from "@api/transaction.ts";
import {getLocale} from "@utils/locale.ts";

export const useTransactionStore = defineStore("transaction", () => {
    const transactions = ref<Transaction[]>([])
    const transactionOffset = ref(0)
    const transactionLimit = 20
    const transactionTotal = ref(0)
    const transactionsLoaded = ref(false)
    const isLoadingTransactions = ref(false)

    const categoryGroupPublicIds = ref<string[]>([])
    const accountPublicId = ref<string | null>(null)

    const bookedFrom = ref<string | null>(null)
    const bookedTo = ref<string | null>(null)

    const fetchUserTransactions = async (reset: boolean = false) => {
        if (isLoadingTransactions.value) return

        if (reset) {
            transactionOffset.value = 0
            transactionTotal.value = 0
            transactions.value = []
            transactionsLoaded.value = false
        }

        if (transactionsLoaded.value && transactionOffset.value >= transactionTotal.value) return

        isLoadingTransactions.value = true

        try {
            const res = await userTransactionRequest({
                limit: transactionLimit,
                offset: transactionOffset.value,
                categoryGroupPublicIds: categoryGroupPublicIds.value,
                locale: getLocale(),
                accountPublicId: accountPublicId.value,
                bookedFrom: bookedFrom.value,
                bookedTo: bookedTo.value,
            })

            const items = res.data.items || []

            transactions.value.push(...items)
            transactionOffset.value += items.length
            transactionTotal.value = res.data.total
            transactionsLoaded.value = true
        } finally {
            isLoadingTransactions.value = false
        }
    }

    const setDateFilter = async (from: string | null, to: string | null) => {
        bookedFrom.value = from
        bookedTo.value = to
        await fetchUserTransactions(true)
    }

    const setCategoryGroupFilter = async (groupIds: string[]) => {
        categoryGroupPublicIds.value = [...groupIds]
        await fetchUserTransactions(true)
    }

    const setAccountFilter = async (accountId: string) => {
        accountPublicId.value = accountId
        await fetchUserTransactions(true)
    }

    const createUserTransaction = async (transaction: TransactionCreate[]) => {
        try {
            await userTransactionCreateRequest(transaction)
            await fetchUserTransactions(true)
        } catch (e) {
        }
    }

    const updateUserTransaction = async (transactionPublicId: string, transaction: TransactionUpdate) => {
        try {
            await userTransactionUpdateRequest(transactionPublicId, transaction)
            await fetchUserTransactions(true)
        } catch (e) {
        }
    }

    const deleteUserTransaction = async (publicId: string) => {
        try {
            await userTransactionDeleteRequest(publicId)
            await fetchUserTransactions(true)
        } catch (e) {
        }
    }

    return {
        //Refs
        transactions,
        transactionTotal,
        isLoadingTransactions,
        bookedFrom,
        bookedTo,
        accountPublicId,
        //CRUD
        createUserTransaction,
        fetchUserTransactions,
        updateUserTransaction,
        deleteUserTransaction,
        //Filters
        setCategoryGroupFilter,
        setDateFilter,
        setAccountFilter
    }
})