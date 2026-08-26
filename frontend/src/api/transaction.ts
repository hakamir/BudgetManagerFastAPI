import api from './axios';
import type {Category} from "@api/category.ts";
import type {AxiosResponse} from "axios";

export interface TransactionForm {
    locale: string;
    total: number;
    limit: number;
    offset: number;
    items: Transaction[];

}

export interface Transaction {
    public_id: string;
    amount: number;
    direction: 'expense' | 'income';
    currency: string;
    label: string;
    description: string | null;
    booked_on: Date;
    category: Category | null;
    created_at: Date;
    updated_at: Date;
}

export interface TransactionCreate {
    category_public_id: string;
    amount: number;
    label: string;
    description: string;
    booked_on: string;
}

export interface TransactionUpdate extends TransactionCreate {
}

export const userTransactionRequest = async (
    limit: number = 50,
    offset: number = 0,
    categoryGroupPublicIds: string[] = [],
    locale: string = 'en-US')
    : Promise<AxiosResponse<TransactionForm>> => {
    return api.get('/api/transactions', {
        params: {
            limit,
            offset,
            category_group_public_ids: categoryGroupPublicIds,
            locale
        },
        paramsSerializer: {
            indexes: null,
        }
    })
}

export const userTransactionCreateRequest = async (
    transaction: TransactionCreate[])
    : Promise<AxiosResponse<Transaction>> => {
    return api.post('/api/transactions', transaction)
}

export const userTransactionUpdateRequest = async (
    transaction_public_id: string,
    transaction: TransactionUpdate)
    : Promise<AxiosResponse<Transaction>> => {
    return api.put(`/api/transactions/${transaction_public_id}`, transaction)
}

export const userTransactionDeleteRequest = async (
    id: string) => {
    return api.delete(`/api/transactions/${id}`)
}
