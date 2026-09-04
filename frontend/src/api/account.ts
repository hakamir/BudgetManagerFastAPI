import api from './axios';
import type {AxiosResponse} from "axios";

export interface AccountBase {
    public_id: string;
    label: string;
    currency: string;
}

export interface Account extends AccountBase {
    initial_balance: number;
    balance: number;
    created_at: Date;
}

export interface AccountCreate {
    label: string;
    currency: string;
    initial_balance: number;
}

export const userAccountRequest = async (): Promise<AxiosResponse<Account[]>> => {
    return api.get("/api/accounts")
}


export const userAccountCreateRequest = async (payload: AccountCreate): Promise<AxiosResponse<Account>> => {
    return api.post("/api/accounts", payload)
}