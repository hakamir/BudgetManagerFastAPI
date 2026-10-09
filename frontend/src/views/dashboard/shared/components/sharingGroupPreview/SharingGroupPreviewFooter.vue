<script setup lang="ts">
import {formatDate} from "@utils/format.ts";
import type {SharingGroupOut} from "@api/sharing.ts";

const props = defineProps<{
  group: SharingGroupOut
}>()
</script>

<template>
      <footer
          class="flex flex-col gap-2 border-t border-zinc-200 px-4 py-2.5 text-[11px] text-zinc-400 sm:flex-row sm:items-center sm:justify-between dark:border-zinc-800 dark:text-zinc-500">
        <span>
          Updated {{ formatDate(group.updated_at) }}
        </span>

        <div class="flex items-center gap-3">
          <span v-if="group.current_period?.closed_at">
            Closed {{ formatDate(group.current_period.closed_at) }}
          </span>

          <span v-if="group.current_period?.settled_at">
            Settled {{ formatDate(group.current_period.settled_at) }}
          </span>
        </div>
      </footer>
</template>

<style scoped>

</style>