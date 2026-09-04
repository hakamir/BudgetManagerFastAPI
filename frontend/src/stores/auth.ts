import {defineStore} from "pinia";
import {ref} from "vue";
import {
    type LoginPayload,
    loginRequest,
    logoutRequest,
    refreshRequest,
    type RegisterPayload,
    registerRequest
} from "@api/auth.ts";
import axios from 'axios';
import {resetAllStores} from "@utils/resetAllStores.ts";

export const useAuthStore = defineStore('auth', () => {
    const accessToken = ref<string | null>(null)
    const isLoading = ref(false)
    const isInitializing = ref(true)
    const error = ref<string | null>(null)

    const isAuthenticated = () => accessToken.value !== null

    const setError = (status: number | undefined, fallback: string) => {
        if (status === 409) {
            error.value = "An account with this email already exists."
        } else if (status === 401) {
            error.value = "Invalid credentials."
        } else if (status === 422) {
            error.value = "Please check your email and password."
        } else {
            error.value = fallback
        }
    }

    const register = async (payload: RegisterPayload): Promise<boolean> => {
        isLoading.value = true
        error.value = null

        try {
            await registerRequest(payload)
            return true
        } catch (err) {
            if (axios.isAxiosError(err)) {
                setError(err.response?.status, "Something went wrong. Please try again.")
            } else {
                error.value = "Unable to register. Please try again."
            }
            return false
        } finally {
            isLoading.value = false
        }
    }

    const login = async (payload: LoginPayload): Promise<boolean> => {
        isLoading.value = true
        error.value = null

        try {
            const response = await loginRequest(payload)
            accessToken.value = response.data.access_token
            return true
        } catch (err) {
            if (axios.isAxiosError(err)) {
                setError(err.response?.status, "Something went wrong. Please try again.")
            } else {
                error.value = "Unable to login. Please try again."
            }
            return false
        } finally {
            isLoading.value = false
        }
    }

    const logout = async (): Promise<void> => {
        try {
            await logoutRequest()
        } finally {
            accessToken.value = null
            resetAllStores()
        }
    }

    const refresh = async (): Promise<string | null> => {
        try {
            const response = await refreshRequest()
            accessToken.value = response.data.access_token
            return accessToken.value
        } catch (err) {
            accessToken.value = null
            return null
        }
    }

    const handleSessionExpired = (): void => {
        accessToken.value = null
    }

    const initialize = async (): Promise<void> => {
        isInitializing.value = true
        await refresh()
        isInitializing.value = false
    }

    const setAccessToken = (token: string | null) => {
        accessToken.value = token
    }

    return {
        accessToken,
        isLoading,
        error,
        isInitializing,
        isAuthenticated,
        register,
        login,
        logout,
        refresh,
        handleSessionExpired,
        initialize,
        setAccessToken,
    }
})