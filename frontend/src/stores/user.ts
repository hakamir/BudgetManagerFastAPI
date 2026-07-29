import {ref} from "vue";
import {type Profile, updateUserProfileRequest, type User, userProfileRequest} from "@api/user.ts";
import {defineStore} from "pinia";


export const useUserStore = defineStore('user', () => {
    const user = ref<User | null>(null)
    const error = ref<string | null>(null)


    const fetchUserProfile = async (): Promise<void> => {
        try {
            const res = await userProfileRequest()
            user.value = res.data
        } catch {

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

    return {user, error, fetchUserProfile, updateUserProfile}
})
