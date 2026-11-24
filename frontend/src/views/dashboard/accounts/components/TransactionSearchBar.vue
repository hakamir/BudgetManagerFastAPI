<script setup lang="ts">
import {onBeforeUnmount, ref, watch} from "vue"
import {useI18n} from 'vue-i18n'
import {useTransactionSearchStore} from "@stores/transactionSearch.ts"
import {useTokenSearchInput, type SearchPrefix} from "@composables/useTokenSearchInput.ts"
import type {TransactionSearchItem} from "@api/transaction.ts"
import TransactionSearchResults from "@views/dashboard/accounts/components/TransactionSearchResults.vue";
import TransactionSearchAdvanced from "@views/dashboard/accounts/components/TransactionSearchAdvanced.vue";

const emit = defineEmits<{
  select: [item: TransactionSearchItem]
}>()

const { t } = useI18n()

const searchStore = useTransactionSearchStore()
const {editorRef, rawValue, isEmpty, onInput, onKeydown, onPaste, insertToken, clear, focusEditor} =
    useTokenSearchInput()

const wrapperRef = ref<HTMLDivElement | null>(null)
const isOpen = ref(false)

let debounceTimer: ReturnType<typeof setTimeout>

watch(rawValue, (value) => {
  clearTimeout(debounceTimer)
  if (!value.trim()) {
    searchStore.reset()
    return
  }
  debounceTimer = setTimeout(() => {
    searchStore.search(value)
  }, 500)
})

const onFocus = () => {
  isOpen.value = true
}

const onDocumentMousedown = (e: MouseEvent) => {
  if (wrapperRef.value && !wrapperRef.value.contains(e.target as Node)) {
    isOpen.value = false
  }
}

const onKeydownGlobal = (e: KeyboardEvent) => {
  if (e.key === "Escape") {
    isOpen.value = false
    editorRef.value?.blur()
  }
  onKeydown(e)
}

const handleApply = async (field: SearchPrefix, value: string) => {
  insertToken(field, value)
  await focusEditor()
}

const handleSelect = (item: TransactionSearchItem) => {
  isOpen.value = false
  emit("select", item)
}

const handleClear = () => {
  clear()
  searchStore.reset()
}

document.addEventListener("mousedown", onDocumentMousedown)
onBeforeUnmount(() => {
  document.removeEventListener("mousedown", onDocumentMousedown)
  clearTimeout(debounceTimer)
})
</script>

<template>
  <div ref="wrapperRef" class="relative w-full max-w-xs">
    <div class="relative">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
           stroke-linecap="round"
           class="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-zinc-400 dark:text-zinc-500">
        <circle cx="11" cy="11" r="7"/>
        <line x1="21" y1="21" x2="16.65" y2="16.65"/>
      </svg>

      <div ref="editorRef" contenteditable="true" role="searchbox" aria-label="Search transactions"
           :data-placeholder="t('dashboard.layout.topbar.searchbar.placeholder')"
           @input="onInput" @keydown="onKeydownGlobal" @paste="onPaste" @focus="onFocus"
           class="w-full pl-9 pr-8 py-2.5 bg-zinc-100 dark:bg-white/5 text-zinc-900 dark:text-white
                  border border-transparent rounded-xl focus:outline-none focus:ring-2
                  focus:ring-royalblue-500/60 transition duration-200 text-sm whitespace-pre-wrap wrap-break-word
                  empty:before:content-[attr(data-placeholder)] empty:before:text-zinc-400
                  dark:empty:before:text-zinc-500"/>

      <button v-if="!isEmpty" @click="handleClear" aria-label="Clear search"
              class="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-zinc-400 dark:text-zinc-500
                     hover:text-zinc-700 dark:hover:text-zinc-300 transition-colors duration-150">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
             stroke-linecap="round">
          <line x1="18" y1="6" x2="6" y2="18"/>
          <line x1="6" y1="6" x2="18" y2="18"/>
        </svg>
      </button>
    </div>

    <Transition enter-active-class="transition duration-150 ease-out"
                enter-from-class="opacity-0 -translate-y-1"
                enter-to-class="opacity-100 translate-y-0"
                leave-active-class="transition duration-100 ease-in"
                leave-from-class="opacity-100 translate-y-0"
                leave-to-class="opacity-0 -translate-y-1">
      <div v-if="isOpen"
           class="absolute -left-9 sm:left-0 right-0 sm:right-auto top-full mt-2 z-40
            w-[min(90vw,640px)]
            max-h-[80vh] overflow-y-auto sm:max-h-none sm:overflow-visible sm:h-125
            bg-white dark:bg-zinc-900 border border-zinc-200 dark:border-white/10
            rounded-2xl shadow-xl shadow-zinc-900/10 dark:shadow-black/40 p-4
            grid grid-cols-1 sm:grid-cols-2 sm:items-stretch gap-4 sm:gap-6
            sm:divide-x sm:divide-zinc-200 sm:dark:divide-white/10">
        <TransactionSearchResults
            class="order-2 sm:order-1"
            :results="searchStore.results"
            :total="searchStore.searchTotal"
            :is-searching="searchStore.isSearching"
            :has-searched="searchStore.hasSearched"
            :query="rawValue"
            @select="handleSelect"
            @load-more="searchStore.loadMore"/>

        <TransactionSearchAdvanced
            class="order-1 sm:order-2 sm:pl-6"
            @apply="handleApply"/>
      </div>
    </Transition>
  </div>
</template>