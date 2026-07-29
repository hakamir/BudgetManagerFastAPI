import api from './axios';


export interface Profile {
    firstname: string
    lastname: string
    currency: string
    locale: string
    timezone: string
    is_completed: boolean
}

export interface User {
    public_id: string
    email: string
    role: string
    profile: Profile
}

export const userProfileRequest = async () => {
    return api.get<User>("/api/users/me")
}

export const updateUserProfileRequest = async (profile: Profile) => {
    return api.put<User>("/api/users/me", profile)
}