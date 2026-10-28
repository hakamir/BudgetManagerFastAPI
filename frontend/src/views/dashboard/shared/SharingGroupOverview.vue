<script setup lang="ts">
import {computed, onMounted, ref} from "vue";
import {useSharingStore} from "@stores/sharing.ts";
import type {
  SharingGroupOut,
  SharingGroupWrite,
} from "@api/sharing.ts";
import SharingGroupCreateModal from "@views/dashboard/shared/components/SharingGroupCreateModal.vue";
import SharingGroupPreview from "@views/dashboard/shared/components/sharingGroupPreview/SharingGroupPreview.vue";
import {useRouter} from "vue-router";

onMounted(async () => {
  await sharingStore.fetchSharingGroups();
  await sharingStore.fetchCurrentPeriodTransactions();
});

const sharingStore = useSharingStore();
const sharingGroups = computed(() => sharingStore.sharingGroups);

const router = useRouter();

// ---- Creation handling --- //

const isCreatNewGroupModalOpen = ref(false)

const handleAddNewGroup = (payload: SharingGroupWrite) => {
  sharingStore.createSharingGroups(payload)
}

const goToSharingGroupDetails = (group: SharingGroupOut) => {
  router.push({
    name: "dashboard-shared-details",
    params: {id: group.public_id},
  })
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <!-- Header -->
    <div class="flex items-center justify-between">
      <div>
        <h1 class="font-display text-2xl font-semibold text-zinc-900 dark:text-white">
          Shared budgets
        </h1>
        <p class="mt-1 text-sm text-zinc-500 dark:text-zinc-400">
          Manage shared budgets with other users
        </p>
      </div>

      <button @click="isCreatNewGroupModalOpen = true"
              class="rounded-full bg-royalblue-500 px-4 py-2 text-sm font-medium text-white
               transition-colors duration-200 hover:bg-royalblue-600"
      >
        + Add New group
      </button>
    </div>

    <!-- Sharing groups preview -->
    <template v-for="group in sharingGroups">
      <SharingGroupPreview :groupId="group.public_id" @showDetails="goToSharingGroupDetails"/>
    </template>

    <!-- Create group modal -->
    <SharingGroupCreateModal v-model="isCreatNewGroupModalOpen"
                             @submit="handleAddNewGroup"/>
  </div>
</template>
