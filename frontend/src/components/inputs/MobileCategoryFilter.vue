<script setup lang="ts">
import {computed, ref} from "vue";
import LucideDynamicIcon from "@components/icons/LucideDynamicIcon.vue";
import type {CategoryGroupWithCategories} from "@api/category.ts";

const props = defineProps<{
  expense: CategoryGroupWithCategories[];
  income: CategoryGroupWithCategories[];
  modelValue: Set<string>;
}>();

const emit = defineEmits<{
  "toggle": [groupId: string];
  "clear": [];
}>();

const open = ref(false);

const selectedCount = computed(() => props.modelValue.size);

const isSelected = (id: string) => props.modelValue.has(id);

const toggle = (id: string) => {
  emit("toggle", id);
};

const clear = () => {
  emit("clear");
  open.value = false;
};
</script>

<template>
  <div class="relative w-full">
    <!-- Trigger -->
    <button
        type="button"
        @click="open = !open"
        class="flex items-center justify-between w-full
               min-h-10 px-3.5 py-2 rounded-xl
               border border-zinc-200 dark:border-white/10
               bg-white dark:bg-white/5
               text-sm text-zinc-700 dark:text-zinc-300
               hover:bg-zinc-50 dark:hover:bg-white/10
               transition-colors duration-150"
    >
      <span class="flex items-center gap-2">
        <LucideDynamicIcon
            name="sliders-horizontal"
            :size="15"
            class-name="text-zinc-400"
        />

        <span>Categories</span>

        <span
            v-if="selectedCount > 0"
            class="min-w-5 h-5 px-1.5 flex items-center justify-center
                   rounded-full text-[11px] font-semibold
                   bg-zinc-900 text-white
                   dark:bg-white dark:text-zinc-900"
        >
          {{ selectedCount }}
        </span>
      </span>

      <LucideDynamicIcon
          :name="open ? 'chevron-up' : 'chevron-down'"
          :size="15"
          class-name="text-zinc-400"
      />
    </button>

    <!-- Popover -->
    <Transition
        enter-active-class="transition duration-150 ease-out"
        enter-from-class="opacity-0 -translate-y-1 scale-[0.98]"
        enter-to-class="opacity-100 translate-y-0 scale-100"
        leave-active-class="transition duration-100 ease-in"
        leave-from-class="opacity-100 translate-y-0 scale-100"
        leave-to-class="opacity-0 -translate-y-1 scale-[0.98]"
    >
      <div
          v-if="open"
          class="absolute z-50 top-full left-0 right-0 mt-2
                 overflow-hidden rounded-2xl
                 border border-zinc-200 dark:border-white/10
                 bg-white dark:bg-zinc-900
                 shadow-xl"
      >
        <div class="max-h-80 overflow-y-auto custom-scrollbar p-2">

          <!-- Expense -->
          <section v-if="expense.length">
            <div class="px-2 pt-1 pb-2">
              <span
                  class="text-[10px] font-semibold uppercase tracking-wider
                         text-zinc-400 dark:text-zinc-500"
              >
                Expense
              </span>
            </div>

            <button
                v-for="group in expense"
                :key="group.public_id"
                type="button"
                @click="toggle(group.public_id)"
                class="flex items-center w-full gap-3
                       px-3 py-2 rounded-xl
                       text-left text-sm
                       transition-colors duration-100"
                :class="isSelected(group.public_id)
                  ? 'bg-orange-500/10 text-orange-700 dark:text-orange-300'
                  : 'text-zinc-700 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-white/5'"
            >
              <span
                  class="shrink-0 w-4 h-4 rounded-md border
                         flex items-center justify-center
                         transition-colors duration-100"
                  :class="isSelected(group.public_id)
                    ? 'border-orange-500 bg-orange-500 text-white'
                    : 'border-zinc-300 dark:border-zinc-600'"
              >
                <LucideDynamicIcon
                    v-if="isSelected(group.public_id)"
                    name="check"
                    :size="11"
                />
              </span>

              <LucideDynamicIcon
                  :name="group.icon?.src"
                  :size="16"
                  :class-name="
                    isSelected(group.public_id)
                      ? 'text-orange-500'
                      : 'text-zinc-400'
                  "
              />

              <span class="truncate">
                {{ group.name }}
              </span>
            </button>
          </section>

          <!-- Separator -->
          <div
              v-if="expense.length && income.length"
              class="my-2 h-px bg-zinc-100 dark:bg-white/5"
          />

          <!-- Income -->
          <section v-if="income.length">
            <div class="px-2 pt-1 pb-2">
              <span
                  class="text-[10px] font-semibold uppercase tracking-wider
                         text-zinc-400 dark:text-zinc-500"
              >
                Income
              </span>
            </div>

            <button
                v-for="group in income"
                :key="group.public_id"
                type="button"
                @click="toggle(group.public_id)"
                class="flex items-center w-full gap-3
                       px-3 py-2 rounded-xl
                       text-left text-sm
                       transition-colors duration-100"
                :class="isSelected(group.public_id)
                  ? 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-300'
                  : 'text-zinc-700 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-white/5'"
            >
              <span
                  class="shrink-0 w-4 h-4 rounded-md border
                         flex items-center justify-center
                         transition-colors duration-100"
                  :class="isSelected(group.public_id)
                    ? 'border-emerald-500 bg-emerald-500 text-white'
                    : 'border-zinc-300 dark:border-zinc-600'"
              >
                <LucideDynamicIcon
                    v-if="isSelected(group.public_id)"
                    name="check"
                    :size="11"
                />
              </span>

              <LucideDynamicIcon
                  :name="group.icon?.src"
                  :size="16"
                  :class-name="
                    isSelected(group.public_id)
                      ? 'text-emerald-500'
                      : 'text-zinc-400'
                  "
              />

              <span class="truncate">
                {{ group.name }}
              </span>
            </button>
          </section>
        </div>

        <!-- Footer -->
        <div
            v-if="selectedCount > 0"
            class="border-t border-zinc-100 dark:border-white/5 px-3 py-2"
        >
          <button
              type="button"
              @click="clear"
              class="flex items-center gap-1.5
                     text-sm font-medium py-2
                     text-zinc-500 dark:text-zinc-400
                     hover:text-zinc-900 dark:hover:text-white
                     transition-colors"
          >
            <LucideDynamicIcon className="bg-zinc-100 dark:bg-zinc-800 p-1 rounded-full" name="x" :size="24"/>
            Clear filters
          </button>
        </div>
      </div>
    </Transition>
  </div>
</template>