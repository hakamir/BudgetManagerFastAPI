import {defineStore} from "pinia";
import {ref} from "vue";
import {
    type TransactionSearchItem,
    userTransactionSearchRequest,
} from "@api/transaction.ts";
import {getLocale} from "@utils/locale.ts";

export const useTransactionSearchStore = defineStore("transactionSearch", () => {
    const query = ref("")
    const results = ref<TransactionSearchItem[]>([])
    const searchOffset = ref(0)
    const searchLimit = 10
    const searchTotal = ref(0)
    const isSearching = ref(false)
    const hasSearched = ref(false)

    // Guards against a slow response for an earlier keystroke overwriting a
    // faster response for a later one.
    let requestId = 0

    const search = async (q: string, reset: boolean = true) => {
        query.value = q

        if (!q.trim()) {
            reset && clear()
            return
        }

        if (reset) {
            searchOffset.value = 0
            searchTotal.value = 0
            results.value = []
        }

        const currentRequestId = ++requestId
        isSearching.value = true

        try {
            const res = await userTransactionSearchRequest(
                q,
                getLocale(),
                searchLimit,
                searchOffset.value,
            )

            // A newer search started while this one was in flight: drop it.
            if (currentRequestId !== requestId) return

            const items = res.data.items || []
            results.value.push(...items)
            searchOffset.value += items.length
            searchTotal.value = res.data.total
            hasSearched.value = true
        } finally {
            if (currentRequestId === requestId) {
                isSearching.value = false
            }
        }
    }

    const loadMore = async () => {
        if (isSearching.value || searchOffset.value >= searchTotal.value) return
        await search(query.value, false)
    }

    const clear = () => {
        query.value = ""
        results.value = []
        searchOffset.value = 0
        searchTotal.value = 0
        hasSearched.value = false
        requestId++  // invalide toute requête en vol
    }

    return {
        query,
        results,
        searchTotal,
        isSearching,
        hasSearched,
        search,
        loadMore,
        clear,
    }
})