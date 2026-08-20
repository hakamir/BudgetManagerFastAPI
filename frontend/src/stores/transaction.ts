import {defineStore} from "pinia";
import {ref} from "vue";
import {type Transaction, userTransactionRequest} from "@api/transaction.ts";

export const useTransactionStore = defineStore("transaction", () => {
    const transactions = ref< Transaction[] | null >(null)

    const fetchUserTransactions = async () => {
        try {
            const res = await userTransactionRequest()
            transactions.value = res.data.items || []
        } catch (e) {
        }
    }

    return {transactions, fetchUserTransactions}
})