import {ref} from "vue";
import {
    type ChangePassword,
    changeUserPasswordRequest, type Profile, updateUserProfileRequest, type User, userProfileRequest
} from "@api/user.ts";
import {defineStore} from "pinia";


export const useUserStore = defineStore('user', () => {
    const user = ref<User | null>(null)
    const error = ref<string | null>(null)
    const isLoadingUser = ref(false)

    const fetchUserProfile = async (): Promise<void> => {
        try {
            isLoadingUser.value = true
            const res = await userProfileRequest()
            user.value = res.data
        } finally {
            isLoadingUser.value = false
        }
    }

    const updateUserProfile = async (profile: Profile): Promise<boolean> => {
        try {
            error.value = null
            const res = await updateUserProfileRequest(profile)
            user.value = res.data

            return true
        } catch {
            error.value = "Unable to update profile"
            return false
        }
    }

    const changeUserPassword = async (payload: ChangePassword) => {
        await changeUserPasswordRequest(payload)
    }

    const reset = () => {
        user.value = null
        error.value = null
    }

    return {user, error, fetchUserProfile, updateUserProfile, changeUserPassword, reset}
})
