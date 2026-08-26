import {defineStore} from "pinia";
import {ref} from "vue";
import {
    type Transaction,
    type TransactionCreate, type TransactionUpdate,
    userTransactionCreateRequest, userTransactionDeleteRequest,
    userTransactionRequest, userTransactionUpdateRequest
} from "@api/transaction.ts";

export const useTransactionStore = defineStore("transaction", () => {
    const transactions = ref<Transaction[] | null>(null)

    const fetchUserTransactions = async () => {
        try {
            const res = await userTransactionRequest()
            transactions.value = res.data.items || []
        } catch (e) {
        }
    }

    const createUserTransaction = async (transaction: TransactionCreate[]) => {
        try {
            await userTransactionCreateRequest(transaction)
            await fetchUserTransactions()
        } catch (e) {
        }
    }

    const updateUserTransaction = async (transactionPublicId: string, transaction: TransactionUpdate) => {
        try {
            await userTransactionUpdateRequest(transactionPublicId, transaction)
            await fetchUserTransactions()
        } catch (e) {
        }
    }

    const deleteUserTransaction = async (publicId: string) => {
        try {
            await userTransactionDeleteRequest(publicId)
            await fetchUserTransactions()
        } catch (e) {
        }
    }

    return {transactions, fetchUserTransactions, createUserTransaction, updateUserTransaction, deleteUserTransaction}
})
