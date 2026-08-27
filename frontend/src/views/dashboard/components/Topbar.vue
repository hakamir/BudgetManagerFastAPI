<script setup lang="ts">

import UserMenu from "@views/dashboard/components/UserMenu.vue";
import {onMounted, ref} from "vue";
import type {TransactionCreate} from "@api/transaction.ts";
import type {CategoryGroupsWithCategoriesByTransactionType} from "@api/category.ts";
import TransactionCreateModal from "@views/dashboard/components/transaction/TransactionCreateModal.vue";
import {useCategoryStore} from "@stores/category.ts";
import {useTransactionStore} from "@stores/transaction.ts";

defineEmits<{ 'toggle-sidebar': [] }>()

const showTransactionCreateModal = ref(false);
const categories = ref<CategoryGroupsWithCategoriesByTransactionType>();
const categoryStore = useCategoryStore();
const transactionStore = useTransactionStore();

onMounted(async () => {
  if (!categoryStore.categoryTree) {
    await categoryStore.fetchCategoryTree();
  }
  categories.value = categoryStore.getAllCategories() as CategoryGroupsWithCategoriesByTransactionType;
})

const openTransactionCreateModal = () => {
  showTransactionCreateModal.value = true;
}

const createTransactions = (transactions: TransactionCreate[]) => {
  transactionStore.createUserTransaction(transactions);
}

</script>

<template>
  <header
      class="sticky top-0 z-30 flex items-center justify-between gap-4 border-b border-zinc-200 dark:border-white/10 bg-white/70 dark:bg-zinc-950/70 backdrop-blur-xl px-4 lg:px-10 py-4">
    <div class="flex items-center gap-3 flex-1">
      <button
          class="lg:hidden text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-white p-1.5 -ml-1.5"
          @click="$emit('toggle-sidebar')"
          aria-label="Open menu"
      >
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
             stroke-linecap="round">
          <line x1="4" y1="6" x2="20" y2="6"/>
          <line x1="4" y1="12" x2="20" y2="12"/>
          <line x1="4" y1="18" x2="20" y2="18"/>
        </svg>
      </button>

      <input
          type="search"
          placeholder="Search transactions..."
          class="w-full max-w-xs px-4 py-2.5 bg-zinc-100 dark:bg-white/5 text-zinc-900 dark:text-white border border-transparent rounded-xl focus:outline-none focus:ring-2 focus:ring-royalblue-500/60 transition duration-200 placeholder:text-zinc-400 dark:placeholder:text-zinc-500 text-sm"
      />
    </div>

    <div class="flex items-center gap-4">
      <button @click="openTransactionCreateModal()"
              class="hidden sm:block text-sm font-medium text-white bg-royalblue-500 hover:bg-royalblue-600 px-4 py-2 rounded-full transition-colors duration-200">
        + Add transaction
      </button>
      <UserMenu/>
    </div>
  </header>

  <!-- Create Transaction Modal -->
  <TransactionCreateModal v-if="categories" v-model="showTransactionCreateModal" :categories="categories" @submit="createTransactions" />
</template>

<style scoped></style>