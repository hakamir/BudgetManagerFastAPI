<script setup lang="ts">
import {Plus} from "@lucide/vue";
import {useI18n} from "vue-i18n";

const emit = defineEmits(['click']);

const { t } = useI18n();

const onClick = () => emit('click');
</script>


<template>
  <button @click="onClick"
          class="lg:col-span-1 rounded-2xl border border-dashed border-zinc-300 dark:border-white/15
               hover:border-royalblue-400 dark:hover:border-royalblue-500 bg-white/40 dark:bg-white/2
               hover:bg-royalblue-50/50 dark:hover:bg-royalblue-500/5 transition-colors duration-200 flex
               flex-col items-center justify-center gap-3 p-6 text-zinc-500 dark:text-zinc-400
               hover:text-royalblue-600 dark:hover:text-royalblue-400"
  >
        <span
            class="flex size-9 items-center justify-center rounded-xl
                   bg-royalblue-500/10 text-royalblue-600
                   dark:bg-royalblue-500/15 dark:text-royalblue-400"
        >
            <Plus :size="18"/>
        </span>
    <span class="text-sm font-medium">{{ t('dashboard.overview.addTransactionButton') }}</span>
  </button>
</template>

<style scoped></style>