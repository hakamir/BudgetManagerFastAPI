import {defineStore} from "pinia";
import {ref} from "vue";
import {type OnboardingStatus, userOnboardingStatusRequest} from "@api/onboarding.ts";

export const useOnboardingStore = defineStore("onboarding", () => {
    const status = ref<OnboardingStatus| null>(null)

    const fetchOnboardingStatus = async (force: boolean = false) => {
        if (status.value && !force) return status.value
        const res = await userOnboardingStatusRequest()
        status.value = res.data
        return status.value
    }

    const reset = () => {
        status.value = null
    }

    return {
        status, fetchOnboardingStatus, reset
    }
})