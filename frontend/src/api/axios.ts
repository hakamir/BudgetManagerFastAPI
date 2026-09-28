import axios, {type AxiosError, type InternalAxiosRequestConfig} from 'axios';
import {useAuthStore} from "@stores/auth.ts";
import {getLocale} from "@utils/locale.ts";

const api = axios.create({
    baseURL: import.meta.env.VITE_API_BASE_URL,
    withCredentials: true,
    headers: {
        'Content-Type': 'application/json',
    },
})

interface RetryableConfig extends InternalAxiosRequestConfig {
    _retry?: number;
}

api.interceptors.request.use((config) => {
    const authStore = useAuthStore();
    if (authStore.accessToken) {
        config.headers.Authorization = `Bearer ${authStore.accessToken}`;
    }
    // Localized endpoints require it; a locale passed explicitly by a call takes precedence.
    config.params = {locale: getLocale(), ...config.params};
    return config;
})

let isRefreshing = false;
let pendingQueue: Array<(token: string | null) => void> = [];

const resolveQueue = (token: string | null) => {
    pendingQueue.forEach(resolve => resolve(token));
    pendingQueue = [];
}

api.interceptors.response.use((response) => response, async (error: AxiosError) => {
    const originalRequest = error.config as RetryableConfig | undefined
    const authStore = useAuthStore();

    const isAuthEndpoint = originalRequest?.url?.includes('/api/auth/')
    const isRefreshEndpoint = originalRequest?.url?.includes('/api/auth/refresh')

    if (error.response?.status !== 401 || isRefreshEndpoint || isAuthEndpoint || !originalRequest || originalRequest._retry) {
        return Promise.reject(error);
    }

    if (isRefreshing) {
        return new Promise((resolve, reject) => {
            pendingQueue.push((token) => {
                if (token) {
                    originalRequest.headers.Authorization = `Bearer ${token}`;
                    resolve(api(originalRequest));
                } else {
                    reject(error);
                }
            });
        })
    }

    isRefreshing = true;

    try {
        const newToken = await authStore.refresh()
        isRefreshing = false;

        if (!newToken) {
            resolveQueue(null)
            authStore.handleSessionExpired()
            return Promise.reject(error);
        }

        resolveQueue(newToken)
        originalRequest.headers.Authorization = `Bearer ${newToken}`;
        return api(originalRequest);
    } catch (refreshError) {
        isRefreshing = false;
        resolveQueue(null)
        authStore.handleSessionExpired()
        return Promise.reject(refreshError);
    }
})

export default api;