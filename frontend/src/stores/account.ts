import {defineStore} from "pinia";
import {ref} from "vue";
import {type Account, type AccountCreate, userAccountCreateRequest, userAccountRequest} from "@api/account.ts";

export const useAccountStore = defineStore("account", () => {
    const accounts = ref<Account[]>([])

    const fetchUserAccounts = async () => {
        accounts.value = []
        const res = await userAccountRequest()
        const items = res.data || []
        accounts.value = items.map((a) => ({
            ...a,
            balance: Number(a.balance),
            initial_balance: Number(a.initial_balance),
            created_at: new Date(a.created_at),
        }))
    }

    const createUserAccount = async (payload: AccountCreate) => {
        await userAccountCreateRequest(payload)
    }

    const reset = () => {
        accounts.value = []
    }

    return {accounts, fetchUserAccounts, createUserAccount, reset}
})