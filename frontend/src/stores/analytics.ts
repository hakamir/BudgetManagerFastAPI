import {defineStore} from "pinia";
import {ref} from "vue";
import {
    type DashboardAnalyticsResponse,
    parseDashboardAnalytics,
    userDashboardAnalyticsRequest,
} from "@api/analytics.ts";
import {getCurrentLocale} from "@/i18n";

export const useAnalyticsStore = defineStore("analytics", () => {
    const dashboardAnalytics = ref<DashboardAnalyticsResponse | null>(null)
    const bookedFrom = ref<string | null>(null)
    const bookedTo = ref<string | null>(null)
    const isLoadingAnalytics = ref<boolean>(false)

    const fetchDashboardAnalytics = async () => {
        if (isLoadingAnalytics.value) return
        isLoadingAnalytics.value = true

        if (!bookedFrom.value || !bookedTo.value) {
            const now = new Date()
            bookedFrom.value = formatDate(new Date(now.getFullYear(), now.getMonth(), 1));
            bookedTo.value = formatDate(new Date(now.getFullYear(), now.getMonth() + 1, 0));
        }
        try {
            const res = await userDashboardAnalyticsRequest({
                booked_from: bookedFrom.value,
                booked_to: bookedTo.value,
                locale: getCurrentLocale()
            })
            dashboardAnalytics.value = parseDashboardAnalytics(res.data)
        } finally {
            isLoadingAnalytics.value = false
        }
    }

    const formatDate = (date: Date): string => {
        return [
            date.getFullYear(),
            String(date.getMonth() + 1).padStart(2, "0"),
            String(date.getDate()).padStart(2, "0")
        ].join("-");
    };

    return {
        dashboardAnalytics,
        bookedFrom,
        bookedTo,
        fetchDashboardAnalytics
    }
})