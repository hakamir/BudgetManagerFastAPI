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

export interface TransactionRequestParams {
    limit?: number
    offset?: number
    categoryGroupPublicIds?: string[]
    locale?: string
    bookedFrom?: string | null
    bookedTo?: string | null
}

export interface TransactionUpdate extends TransactionCreate {
}

export const SearchMatchField = {
    LABEL: 'label',
    DESCRIPTION: 'description',
    CATEGORY: 'category',
    CATEGORY_GROUP: 'category_group',
    AMOUNT: 'amount',
    DATE: 'date',
} as const

export type SearchMatchField = typeof SearchMatchField[keyof typeof SearchMatchField]

export interface TransactionSearchItem extends Transaction {
    matched_fields: SearchMatchField[]
}

export interface TransactionSearchResponse {
    locale: string
    query: string
    total: number
    limit: number
    offset: number
    items: TransactionSearchItem[]
}

export const userTransactionRequest = async ({
                                                 limit = 50,
                                                 offset = 0,
                                                 categoryGroupPublicIds = [],
                                                 locale = 'en-US',
                                                 bookedFrom = null,
                                                 bookedTo = null,
                                             }: TransactionRequestParams = {}): Promise<AxiosResponse<TransactionForm>> => {
    return api.get('/api/transactions', {
        params: {
            limit,
            offset,
            category_group_public_ids: categoryGroupPublicIds,
            locale,
            booked_from: bookedFrom,
            booked_to: bookedTo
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


export const userTransactionSearchRequest = async (
    q: string,
    locale = 'en-US',
    limit = 10,
    offset = 0,
): Promise<AxiosResponse<TransactionSearchResponse>> => {
    return api.get<TransactionSearchResponse>(`/api/transactions/search`, {params: {q, locale, limit, offset}})
}