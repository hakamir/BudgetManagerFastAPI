<script setup lang="ts">
import {formatDate} from "@utils/format.ts";
import type {SharingGroupOut} from "@api/sharing.ts";
import {useSharingStore} from "@stores/sharing.ts";
import {computed} from "vue";

const props = defineProps<{
  group: SharingGroupOut
}>()

const sharingStore = useSharingStore()

// Get current period
const currentPeriod = computed(() => sharingStore.getCurrentPeriod(props.group))
</script>

<template>
      <footer
          class="flex flex-col gap-2 border-t border-zinc-200 px-4 py-2.5 text-[11px] text-zinc-400 sm:flex-row sm:items-center sm:justify-between dark:border-zinc-800 dark:text-zinc-500">
        <span>
          Updated {{ formatDate(group.updated_at) }}
        </span>

        <div class="flex items-center gap-3">
          <span v-if="currentPeriod?.closed_at">
            Closed {{ formatDate(currentPeriod.closed_at) }}
          </span>

          <span v-if="currentPeriod?.settled_at">
            Settled {{ formatDate(currentPeriod.settled_at) }}
          </span>
        </div>
      </footer>
</template>

<style scoped>

</style>