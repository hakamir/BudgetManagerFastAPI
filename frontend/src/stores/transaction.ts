import {defineStore} from "pinia";
import {ref} from "vue";
import {
    type Transaction,
    type TransactionCreate, type TransactionUpdate,
    userTransactionCreateRequest, userTransactionDeleteRequest,
    userTransactionRequest, userTransactionUpdateRequest
} from "@api/transaction.ts";

export const useTransactionStore = defineStore("transaction", () => {
    const transactions = ref<Transaction[]>([])
    const transactionOffset = ref(0)
    const transactionLimit = 20
    const transactionTotal = ref(0)
    const transactionsLoaded = ref(false)
    const isLoadingTransactions = ref(false)

    const categoryGroupPublicIds = ref<string[]>([])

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
            const res = await userTransactionRequest(
                transactionLimit,
                transactionOffset.value,
                categoryGroupPublicIds.value,
            )

            const items = res.data.items || []

            transactions.value.push(...items)
            transactionOffset.value += items.length
            transactionTotal.value = res.data.total
            transactionsLoaded.value = true
        } finally {
            isLoadingTransactions.value = false
        }
    }

    const setCategoryGroupFilter = async (groupIds: string[]) => {
        categoryGroupPublicIds.value = [...groupIds]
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
        transactions, transactionTotal, isLoadingTransactions,
        fetchUserTransactions, createUserTransaction, updateUserTransaction, deleteUserTransaction, setCategoryGroupFilter
    }
})