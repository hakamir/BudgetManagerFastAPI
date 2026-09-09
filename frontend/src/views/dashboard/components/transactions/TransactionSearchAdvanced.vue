<script setup lang="ts">
import { reactive, ref } from "vue"
import { ChevronDown } from "@lucide/vue"
import type { SearchPrefix } from "@composables/useTokenSearchInput.ts"

const emit = defineEmits<{
  apply: [field: SearchPrefix, value: string]
}>()

const values = reactive<Record<SearchPrefix, string>>({
  label: "", description: "", category: "", group: "", amount: "", date: "",
})

const fields: { field: SearchPrefix; label: string; placeholder: string }[] = [
  { field: "label", label: "Label", placeholder: "e.g. Courses" },
  { field: "category", label: "Category", placeholder: "e.g. Groceries" },
  { field: "group", label: "Category group", placeholder: "e.g. Food" },
  { field: "description", label: "Description", placeholder: "e.g. Weekly shop" },
  { field: "amount", label: "Amount", placeholder: "e.g. 42.50" },
  { field: "date", label: "Date", placeholder: "e.g. 2026, 2026-08, 2026-08-15" },
]

const advancedOpen = ref(false)

const apply = (field: SearchPrefix) => {
  const value = values[field]
  if (!value.trim()) return
  emit("apply", field, value)
  values[field] = ""
}
</script>

<template>
  <div class="space-y-3">
    <!-- Desktop title -->
    <p class="hidden lg:block px-1 text-xs font-medium text-zinc-500 dark:text-zinc-400 uppercase tracking-wide">
      Advanced search
    </p>

    <!-- Mobile toggle -->
    <button
        type="button"
        @click="advancedOpen = !advancedOpen"
        class="lg:hidden flex items-center justify-between w-full px-1
               text-xs font-medium text-zinc-500 dark:text-zinc-400
               uppercase tracking-wide"
    >
      <span>Advanced search</span>

      <ChevronDown
          :size="15"
          class="transition-transform duration-200"
          :class="{ 'rotate-180': advancedOpen }"
      />
    </button>

    <!-- Fields -->
    <div
        class="space-y-3"
        :class="{ 'hidden lg:block': !advancedOpen }"
    >
      <div v-for="f in fields" :key="f.field" class="space-y-1">
        <label
            :for="`adv-${f.field}`"
            class="px-1 text-xs text-zinc-500 dark:text-zinc-400"
        >
          {{ f.label }}
        </label>

        <div class="flex gap-1.5">
          <input
              :id="`adv-${f.field}`"
              v-model="values[f.field]"
              type="text"
              :placeholder="f.placeholder"
              @keydown.enter.prevent="apply(f.field)"
              class="flex-1 min-w-0 px-3 py-2 bg-zinc-100 dark:bg-white/5
                     text-zinc-900 dark:text-white text-sm rounded-lg
                     border border-transparent focus:outline-none
                     focus:ring-2 focus:ring-royalblue-500/60 transition duration-200
                     placeholder:text-zinc-400 dark:placeholder:text-zinc-500"
          />

          <button
              type="button"
              @click="apply(f.field)"
              :disabled="!values[f.field].trim()"
              class="px-2.5 rounded-lg text-xs font-medium
                     text-royalblue-600 dark:text-royalblue-400
                     hover:bg-zinc-100 dark:hover:bg-white/5
                     disabled:opacity-30 disabled:hover:bg-transparent
                     transition-colors duration-150"
          >
            Add
          </button>
        </div>
      </div>
    </div>
  </div>
</template>