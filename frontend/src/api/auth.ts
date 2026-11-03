import api from './axios';

export interface RegisterPayload {
    email: string;
    password: string;
}

export interface LoginPayload extends RegisterPayload {}

export interface MessageResponse {
    message: string;
}

export interface TokenResponse {
    access_token: string;
    token_type: string;
}

export interface ResetPasswordPayload {
    token: string;
    new_password: string;
}

export interface ForgotPasswordPayload {
    email: string;
}

export const registerRequest = (payload: RegisterPayload) => {
    return api.post<MessageResponse>("/api/auth/register", payload)
}

export const loginRequest = (payload: LoginPayload) => {
    return api.post<TokenResponse>("/api/auth/login", payload)
}

export const refreshRequest = () => {
    return api.post<TokenResponse>("/api/auth/refresh")
}

export const logoutRequest = () => {
    return api.post<MessageResponse>("/api/auth/logout")
}

export const resetPasswordRequest = (payload: ResetPasswordPayload) => {
    return api.post<MessageResponse>("/api/auth/reset-password", payload)
}

export const forgotPasswordRequest = (payload: ForgotPasswordPayload) => {
    return api.post<MessageResponse>("/api/auth/forgot-password", payload)
}