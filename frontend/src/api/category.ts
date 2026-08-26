import api from "@api/axios.ts";
import type {AxiosResponse} from "axios";

export interface Icon {
    id: number;
    name: string;
    src: string;
}

export interface Category {
    public_id: string;
    name: string;
    icon: Icon | null;
}

export interface CategoryGroup {
    public_id: string;
    name: string;
    icon: Icon | null;
}

export interface CategoryGroupWithCategories extends CategoryGroup {
    categories: Category[];
}

export interface CategoryGroupsByTransactionType {
    expense: CategoryGroup[]
    income: CategoryGroup[]
}

export interface CategoryGroupsWithCategoriesByTransactionType {
    expense: CategoryGroupWithCategories[]
    income: CategoryGroupWithCategories[]
}

export interface CategoryGroupsResponse {
    locale: string;
    system: CategoryGroupsByTransactionType;
    user: CategoryGroupsByTransactionType
}

export interface CategoryGroupWithCategoriesResponse {
    locale: string;
    system: CategoryGroupsWithCategoriesByTransactionType
    user: CategoryGroupsWithCategoriesByTransactionType;
}

export const categoryGroupRequest = async (
    locale: string = "en-US"
): Promise<AxiosResponse<CategoryGroupsResponse> | null> => {
    try {
        return api.get("/api/category-groups", { params: { locale } })
    } catch (error) {
        console.error(error)
        return null
    }
}

export const categoryTreeRequest = async (
    locale: string = "en-US"
): Promise<AxiosResponse<CategoryGroupWithCategoriesResponse> | null> => {
    try {
        return api.get("/api/category-groups/tree", { params: { locale } })
    } catch (error) {
        console.error(error)
        return null
    }
}

export const categoryFromGroupByIdRequest = async (id: string): Promise<AxiosResponse<Category[]> | null> => {
    try {
        return await api.get(`/api/category-groups/${id}/categories`)
    } catch (error) {
        console.error(error)
        return null
    }
}
