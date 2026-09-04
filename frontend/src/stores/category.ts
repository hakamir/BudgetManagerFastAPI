import {defineStore} from "pinia";
import {ref} from "vue";
import {
    categoryGroupRequest, type CategoryGroupsByTransactionType,
    type CategoryGroupsResponse, type CategoryGroupsWithCategoriesByTransactionType,
    type CategoryGroupWithCategoriesResponse,
    categoryTreeRequest
} from "@api/category.ts";
import {getLocale} from "@utils/locale.ts";

export const useCategoryStore = defineStore('category', () => {
    const categoryTree = ref<CategoryGroupWithCategoriesResponse>()
    const categoryGroups = ref<CategoryGroupsResponse>()

    const fetchCategoryTree = async () => {
        try {
            const res = await categoryTreeRequest(getLocale());
            categoryTree.value = res?.data;
        } catch (e) {
            console.error(e);
        }
    }

    const fetchCategoryGroup = async () => {
        try {
            const res = await categoryGroupRequest(getLocale());
            categoryGroups.value = res?.data;
        } catch (e) {
            console.error(e);
        }
    }

    const getAllCategories = (groupOnly: boolean = false): CategoryGroupsByTransactionType | CategoryGroupsWithCategoriesByTransactionType => {
        let system;
        let user;
        if (groupOnly) {
            system = categoryGroups.value?.system
            user = categoryGroups.value?.user
        } else {
            system = categoryTree.value?.system;
            user = categoryTree.value?.user;
        }


        return {
            expense: [
                ...(system?.expense ?? []),
                ...(user?.expense ?? []),
            ],
            income: [
                ...(system?.income ?? []),
                ...(user?.income ?? []),
            ],
        }
    }

    const reset = () => {
        categoryTree.value = undefined
        categoryGroups.value = undefined
    }

    return {categoryTree, categoryGroups, fetchCategoryTree, fetchCategoryGroup, getAllCategories, reset}
});