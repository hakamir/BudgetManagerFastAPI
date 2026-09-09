import {defineStore} from "pinia";
import {ref} from "vue";
import {
    type CategoryGroupAnalyticsResponse,
    type Granularity,
    categoryGroupAnalyticsRequest,
    parseCategoryGroupAnalytics,
} from "@api/analytics.ts";
import {convertDateForGranularity} from "@utils/dateConversion.ts";
import {getLocale} from "@utils/locale.ts";

export const useCategoryGroupAnalyticsStore = defineStore("categoryGroupAnalytics", () => {
    const data = ref<CategoryGroupAnalyticsResponse | null>(null)
    const loading = ref(false)
    const error = ref<string | null>(null)

    const categoryGroupId = ref<string | null>(null)
    const bookedFrom = ref<string | null>(null)
    const bookedTo = ref<string | null>(null)
    const granularity = ref<Granularity>("day")

    const formatDate = (date: Date): string => {
        return [
            date.getFullYear(),
            String(date.getMonth() + 1).padStart(2, "0"),
            String(date.getDate()).padStart(2, "0")
        ].join("-");
    };

    const ensureDefaultRange = () => {
        if (!bookedFrom.value || !bookedTo.value) {
            const now = new Date()
            bookedFrom.value = formatDate(new Date(now.getFullYear(), now.getMonth(), 1))
            bookedTo.value = formatDate(new Date(now.getFullYear(), now.getMonth() + 1, 0))
        }
    }

    const fetchCategoryGroupAnalytics = async (options?: {
        publicId?: string
        bookedFrom?: string
        bookedTo?: string
        granularity?: Granularity
    }) => {
        if (options?.publicId) {
            categoryGroupId.value = options.publicId
        }

        if (options?.bookedFrom) bookedFrom.value = options.bookedFrom
        if (options?.bookedTo) bookedTo.value = options.bookedTo
        if (options?.granularity) granularity.value = options.granularity

        if (!categoryGroupId.value) {
            return
        }

        ensureDefaultRange()

        loading.value = true
        error.value = null

        try {
            const res = await categoryGroupAnalyticsRequest({
                public_id: categoryGroupId.value,
                booked_from: bookedFrom.value!,
                booked_to: bookedTo.value!,
                granularity: granularity.value,
                locale: getLocale()
            })

            data.value = parseCategoryGroupAnalytics(res.data)
        } catch (e) {
            error.value = "Unable to load category analytics."
            throw e
        } finally {
            loading.value = false
        }
    }

    const setGranularity = async (value: Granularity) => {
        granularity.value = value
        bookedFrom.value = convertDateForGranularity(bookedFrom.value, granularity.value, "from")
        bookedTo.value = convertDateForGranularity(bookedTo.value, granularity.value, "to")
        await fetchCategoryGroupAnalytics()
    }

    const setRange = async (from: string | null, to: string | null) => {
        if (!from || !to) return
        bookedFrom.value = convertDateForGranularity(from, granularity.value, "from")
        bookedTo.value = convertDateForGranularity(to, granularity.value, "to")
        await fetchCategoryGroupAnalytics()
    }

    const reset = () => {
        data.value = null
        categoryGroupId.value = null
        bookedFrom.value = null
        bookedTo.value = null
        granularity.value = "day"
    }

    return {
        data,
        loading,
        error,
        categoryGroupId,
        bookedFrom,
        bookedTo,
        granularity,
        fetchCategoryGroupAnalytics,
        setGranularity,
        setRange,
        reset,
    }
})