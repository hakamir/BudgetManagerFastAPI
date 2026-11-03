import api from './axios';
import type {AxiosResponse} from "axios";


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

export interface ChangePassword {
  old_password: string
  new_password: string
}

export const userProfileRequest = async (): Promise<AxiosResponse<User>> => {
  return api.get("/api/users/me")
}

export const updateUserProfileRequest = async (profile: Profile): Promise<AxiosResponse<User>> => {
  const payload = {
    firstname: profile.firstname,
    lastname: profile.lastname,
    currency: profile.currency,
    locale: profile.locale,
    timezone: profile.timezone,
  }
  return api.put("/api/users/me", payload)
}

export const changeUserPasswordRequest = async (password: ChangePassword): Promise<AxiosResponse<void>> => {
  return api.patch("/api/users/me/change-password", password)
}
