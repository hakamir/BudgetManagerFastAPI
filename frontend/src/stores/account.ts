import {defineStore} from "pinia";
import {ref} from "vue";
import {type Account, userAccountRequest} from "@api/account.ts";

export const useAccountStore = defineStore("account", () => {
    const accounts = ref<Account[]>([])

    const fetchUserAccounts = async () => {
        accounts.value = []
        const res = await userAccountRequest()
        accounts.value = res.data || []
    }

    return {accounts, fetchUserAccounts}
})