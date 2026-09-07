import {defineStore} from "pinia";
import {ref} from "vue";
import {
    type CategoryAnalyticsResponse,
    userCategoryAnalyticsRequest
} from "@api/analytics.ts";

export const useAnalyticsStore = defineStore("analytics", () => {
    const series = ref<CategoryAnalyticsResponse>()

    const fetchCategoryAnalytics = async () => {
        const response = await userCategoryAnalyticsRequest({
            booked_from: null,
            booked_to: null,
            locale: "en-US",
            granularity: "day",
            account_public_id: null,
            category_group_public_ids: [],
            category_public_ids: []
        })
        series.value = response.data
    }

    return {series, fetchCategoryAnalytics}
})