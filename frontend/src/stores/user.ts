import {ref} from "vue";
import {
  type ChangePassword,
  changeUserPasswordRequest,
  deleteAvatarRequest,
  type Profile,
  updateUserProfileRequest,
  uploadAvatarRequest,
  type User,
  userProfileRequest
} from "@api/user.ts";
import {defineStore} from "pinia";
import {setLocale} from "@/i18n";


export const useUserStore = defineStore('user', () => {
  const user = ref<User | null>(null)
  const error = ref<string | null>(null)
  const isLoadingUser = ref(false)

  const fetchUserProfile = async (): Promise<void> => {
    try {
      isLoadingUser.value = true
      const res = await userProfileRequest()
      user.value = res.data
      setLocale(res.data.profile.locale)
    } finally {
      isLoadingUser.value = false
    }
  }

  const updateUserProfile = async (profile: Profile): Promise<boolean> => {
    try {
      error.value = null
      const res = await updateUserProfileRequest(profile)
      user.value = res.data
      setLocale(res.data.profile.locale)
      return true
    } catch {
      error.value = "Unable to update profile"
      return false
    }
  }

  const changeUserPassword = async (payload: ChangePassword) => {
    await changeUserPasswordRequest(payload)
  }

  // Avatar actions let errors propagate: the modal maps HTTP statuses to messages
  const uploadAvatar = async (image: Blob): Promise<void> => {
    const res = await uploadAvatarRequest(image)
    user.value = res.data
  }

  const deleteAvatar = async (): Promise<void> => {
    await deleteAvatarRequest()
    if (user.value) user.value.profile.avatar_url = null
  }

  const reset = () => {
    user.value = null
    error.value = null
  }

  return {
    user,
    error,
    isLoadingUser,
    fetchUserProfile,
    updateUserProfile,
    changeUserPassword,
    uploadAvatar,
    deleteAvatar,
    reset
  }
})