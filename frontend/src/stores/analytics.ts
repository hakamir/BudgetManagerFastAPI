import {defineStore} from "pinia";
import {ref} from "vue";
import {
    type CategoryAnalyticsResponse, type Granularity,
    userCategoryAnalyticsRequest
} from "@api/analytics.ts";
import {getLocale} from "@utils/locale.ts";
import {convertDateForGranularity} from "@utils/dateConversion.ts";

export const useAnalyticsStore = defineStore("analytics", () => {
    const groups = ref<CategoryAnalyticsResponse[]>()
    const bookedFrom = ref<string | null>(null)
    const bookedTo = ref<string | null>(null)
    const locale = ref<string | undefined>(getLocale())
    const granularity = ref<Granularity>("day")
    const accountPublicId = ref<string | null>(null)
    const categoryGroupPublicIds = ref<string[]>([])
    const categoryPublicIds = ref<string[]>([])

    const fetchCategoryAnalytics = async (reset: boolean = false) => {
        if (reset) {
            bookedFrom.value = null
            bookedTo.value = null
            accountPublicId.value = null
            categoryGroupPublicIds.value = []
            categoryPublicIds.value = []
        }
        const response = await userCategoryAnalyticsRequest({
            booked_from: bookedFrom.value,
            booked_to: bookedTo.value,
            locale: locale.value,
            granularity: granularity.value,
            account_public_id: accountPublicId.value,
            category_group_public_ids: categoryGroupPublicIds.value,
            category_public_ids: categoryPublicIds.value
        })
        groups.value = response.data
    }

    const setGranularity = async (value: Granularity) => {
        bookedFrom.value = convertDateForGranularity(bookedFrom.value, value, "from")
        bookedTo.value = convertDateForGranularity(bookedTo.value, value, "to")

        granularity.value = value
        await fetchCategoryAnalytics()
    }

    const setDateFilter = async (from: string | null, to: string | null) => {
        bookedFrom.value = from
        bookedTo.value = to
        await fetchCategoryAnalytics()
    }

    const setCategoryGroupFilter = async (groupIds: string[]) => {
        categoryGroupPublicIds.value = [...groupIds]
        await fetchCategoryAnalytics()
    }

    const setAccountFilter = async (accountId: string) => {
        accountPublicId.value = accountId
        await fetchCategoryAnalytics()
    }

    return {
        groups,
        granularity,
        bookedFrom,
        bookedTo,
        fetchCategoryAnalytics,
        setGranularity,
        setDateFilter,
        setCategoryGroupFilter,
        setAccountFilter,
    }
})