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

export const userTransactionRequest = async (): Promise<AxiosResponse<TransactionForm>> => {
    return api.get('/api/transactions')
}