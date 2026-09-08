import api from './axios';
import type {AxiosResponse} from "axios";

export interface Series {
    date: string
    amount: number
}

export interface CategoryRef {
    public_id: string
    name: string
}

export type Granularity = 'day' | 'week' | 'month' | 'year'

export interface CategoryAnalytic {
    category: CategoryRef
    total: number
    series: Series[]
}

export interface CategoryAnalyticsResponse {
    public_id: string
    name: string
    categories: CategoryAnalytic[]
}

export interface CategoryAnalyticsRequestParams {
    booked_from?: string | null // Format YYYY-MM-DD
    booked_to?: string | null   // Format YYYY-MM-DD
    locale?: string
    granularity?: Granularity
    account_public_id?: string | null
    category_group_public_ids?: string[]
    category_public_ids?: string[]
}

export const userCategoryAnalyticsRequest = async ({
                                                       booked_from = null,
                                                       booked_to = null,
                                                       locale = "en-US",
                                                       granularity = 'day',
                                                       account_public_id = null,
                                                       category_group_public_ids = [],
                                                       category_public_ids = []
                                                   }: CategoryAnalyticsRequestParams): Promise<AxiosResponse<CategoryAnalyticsResponse[]>> => {
    return api.get("/api/analytics/categories", {
        params: {
            booked_from,
            booked_to,
            locale,
            granularity,
            account_public_id,
            category_group_public_ids,
            category_public_ids
        },
        paramsSerializer: {
            indexes: null,
        }
    })
}