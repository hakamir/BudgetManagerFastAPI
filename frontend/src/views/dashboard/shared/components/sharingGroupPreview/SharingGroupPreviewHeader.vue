<script setup lang="ts">
import SharingGroupOptionMenu from "@views/dashboard/shared/components/SharingGroupOptionMenu.vue";
import type {SharingGroupOut} from "@api/sharing.ts";
import {formatDate} from "@utils/format.ts";

const props = defineProps<{
  group: SharingGroupOut;
  isOwner: boolean;
}>();

const emit = defineEmits<{
  invite: [];
  delete: [];
}>();

</script>

<template>
  <header
      class="flex flex-col gap-3 border-b border-zinc-200 px-4 py-3 sm:flex-row sm:items-center sm:justify-between dark:border-zinc-800">
    <div class="flex min-w-0 items-center gap-3">
      <div
          class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-zinc-200 text-sm font-semibold text-zinc-600 dark:border-zinc-700 dark:text-zinc-300">
        {{ group.name.charAt(0).toUpperCase() }}
      </div>

      <div class="min-w-0">
        <h2 class="truncate text-sm font-semibold text-zinc-900 dark:text-zinc-100">
          {{ group.name }}
        </h2>

        <div class="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-zinc-500 dark:text-zinc-400">
          <span>{{ group.currency }}</span>
          <span class="text-zinc-300 dark:text-zinc-700">·</span>
          <span>{{ group.members.length }} members</span>
          <span class="hidden sm:inline text-zinc-300 dark:text-zinc-700">·</span>
          <span class="hidden sm:inline">Created {{ formatDate(group.created_at) }}</span>
        </div>
      </div>
    </div>

    <div class="flex items-center gap-2">
          <span v-if="group.pending_terms"
                class="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-700 dark:bg-amber-950/40 dark:text-amber-400">
            Terms pending
          </span>

      <span v-if="group.archived_at"
            class="rounded-full bg-zinc-100 px-2 py-0.5 text-[11px] font-medium text-zinc-500 dark:bg-zinc-800 dark:text-zinc-400">
            Archived
          </span>

      <span v-else
            class="rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-400">
            Active
          </span>
      <SharingGroupOptionMenu v-if="isOwner"
                              :group="group"
                              @delete="emit('delete')"
                              @invite="emit('invite')"/>
    </div>
  </header>
</template>
