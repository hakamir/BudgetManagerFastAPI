<script setup lang="ts">
import {computed, onMounted, ref} from "vue";
import {useSharingStore} from "@stores/sharing.ts";
import type {
  SharingGroupOut, SharingGroupWrite,
  SharingMemberOut,
} from "@api/sharing.ts";
import SharingGroupCreateModal from "@views/dashboard/shared/components/SharingGroupCreateModal.vue";
import SharingGroupConfirmDeletionModal from "@views/dashboard/shared/components/SharingGroupConfirmDeletionModal.vue";
import SharingGroupInviteModal from "@views/dashboard/shared/components/SharingGroupInviteModal.vue";
import SharingGroupPreviewHeader
  from "@views/dashboard/shared/components/sharingGroupPreview/SharingGroupPreviewHeader.vue";
import SharingGroupPreviewFooter
  from "@views/dashboard/shared/components/sharingGroupPreview/SharingGroupPreviewFooter.vue";
import SharingGroupPreviewMembers
  from "@views/dashboard/shared/components/sharingGroupPreview/SharingGroupPreviewMembers.vue";
import SharingGroupPreviewMain
  from "@views/dashboard/shared/components/sharingGroupPreview/SharingGroupPreviewMain.vue";

const sharingStore = useSharingStore();

onMounted(async () => {
  await sharingStore.fetchSharingGroups();
  await sharingStore.fetchCurrentPeriodTransactions();
});

const sharingGroups = computed(() => sharingStore.sharingGroups);


const getMemberName = (member: SharingMemberOut | undefined) => {
  if (!member) return "Unknown user";

  const name = [member.first_name, member.last_name].filter(Boolean).join(" ");

  return name || "Unknown user";
};

const getInitials = (member: SharingMemberOut) => {
  const initials = `${member.first_name?.charAt(0) ?? ""}${member.last_name?.charAt(0) ?? ""}`;

  return initials.toUpperCase() || "?";
};

// ---- Creation handling --- //

const isCreatNewGroupModalOpen = ref(false)

const handleAddNewGroup = (payload: SharingGroupWrite) => {
  sharingStore.createSharingGroups(payload)
}

// ---- Deletion handling --- //

let selectedGroupForDeletion = ref<SharingGroupOut | null>(null)
const isDeleteSharingGroupOpenModal = ref(false)

const handleDelete = (group: SharingGroupOut) => {
  selectedGroupForDeletion.value = group
  isDeleteSharingGroupOpenModal.value = true
}

const confirmDelete = (groupId: string) => {
  sharingStore.deleteSharingGroup(groupId)
}

// ---- Invitation handling --- //

let selectedGroupForInvitation = ref<SharingGroupOut | null>(null)
const isInvitingSharingGroupOpenModal = ref(false)
const inviteError = ref('')
const isInviting = ref(false)

const handleInvite = (group: SharingGroupOut) => {
  selectedGroupForInvitation.value = group
  inviteError.value = ''
  isInvitingSharingGroupOpenModal.value = true
}

const confirmInviteNewMember = async (
    groupId: string,
    memberEmail: string,
) => {
  isInviting.value = true
  inviteError.value = ''

  try {
    await sharingStore.inviteNewMemberToGroup(groupId, {
      email: memberEmail,
    })

    isInvitingSharingGroupOpenModal.value = false
  } catch (error: any) {
    inviteError.value = error.response.data.detail
  } finally {
    isInviting.value = false
  }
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
    <section v-for="group in sharingGroups"
             :key="group.public_id"
             class="overflow-hidden rounded-xl border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900">
      <!-- Header -->
      <SharingGroupPreviewHeader :group="group"
                                 :is-owner="sharingStore.isOwner(group)"
                                 @delete="handleDelete(group)"
                                 @invite="handleInvite(group)"/>

      <!-- Members -->
      <SharingGroupPreviewMembers :group="group"
                                  :getMemberName="getMemberName"
                                  :getInitials="getInitials"/>

      <!-- Main content -->
      <SharingGroupPreviewMain :group="group"
                               :getMemberName="getMemberName"
                               :getInitials="getInitials"/>

      <!-- Footer -->
      <SharingGroupPreviewFooter :group="group"/>
    </section>

    <!-- Create group modal -->
    <SharingGroupCreateModal v-model="isCreatNewGroupModalOpen"
                             @submit="handleAddNewGroup"/>
    <!-- Invite member modal -->
    <SharingGroupInviteModal v-if="selectedGroupForInvitation"
                             v-model="isInvitingSharingGroupOpenModal"
                             :group="selectedGroupForInvitation"
                             :error-message="inviteError"
                             :is-submitting="isInviting"
                             @submit="confirmInviteNewMember"/>
    <!-- Delete group modal -->
    <SharingGroupConfirmDeletionModal v-if="selectedGroupForDeletion"
                                      v-model="isDeleteSharingGroupOpenModal"
                                      :group="selectedGroupForDeletion"
                                      @delete="confirmDelete"/>
  </div>
</template>
