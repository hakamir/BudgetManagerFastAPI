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