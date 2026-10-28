<script setup lang="ts">
import SharingGroupPreviewHeader
  from "@views/dashboard/shared/components/sharingGroupPreview/SharingGroupPreviewHeader.vue";
import SharingGroupPreviewMembers
  from "@views/dashboard/shared/components/sharingGroupPreview/SharingGroupPreviewMembers.vue";
import SharingGroupPreviewFooter
  from "@views/dashboard/shared/components/sharingGroupPreview/SharingGroupPreviewFooter.vue";
import SharingGroupPreviewMain
  from "@views/dashboard/shared/components/sharingGroupPreview/SharingGroupPreviewMain.vue";
import SharingGroupInviteModal from "@views/dashboard/shared/components/SharingGroupInviteModal.vue";
import SharingGroupConfirmDeletionModal from "@views/dashboard/shared/components/SharingGroupConfirmDeletionModal.vue";
import type {SharingGroupOut, SharingMemberOut} from "@api/sharing.ts";
import {useSharingStore} from "@stores/sharing.ts";
import {computed, ref} from "vue";

const sharingStore = useSharingStore();

const props = defineProps<{
  groupId: string
}>()

const group = computed(() => {
  return sharingStore.sharingGroups.find((group) => group.public_id === props.groupId);
})

const emit = defineEmits<{
  'showDetails': [SharingGroupOut]
}>()

const getMemberName = (member: SharingMemberOut | undefined) => {
  if (!member) return "Unknown user";

  const name = [member.first_name, member.last_name].filter(Boolean).join(" ");

  return name || "Unknown user";
};

const getInitials = (member: SharingMemberOut) => {
  const initials = `${member.first_name?.charAt(0) ?? ""}${member.last_name?.charAt(0) ?? ""}`;

  return initials.toUpperCase() || "?";
};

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
    await sharingStore.inviteNewMemberToGroup(groupId, {email: memberEmail})

    isInvitingSharingGroupOpenModal.value = false
  } catch (error: any) {
    inviteError.value = error.response.data.detail
  } finally {
    isInviting.value = false
  }
}

const onShowDetails = (group: SharingGroupOut) => {
  if (isInvited.value) return
  emit("showDetails", group)
}

const isInvited = computed(() => {
  if (!group.value) return false
  return sharingStore.isInvited(group.value)
})
</script>


<template>
  <section v-if="group"
           @click="onShowDetails(group)"
           :key="group.public_id"
           class="overflow-hidden rounded-xl border border-zinc-200 bg-white dark:border-zinc-800
             dark:bg-zinc-900"
           :class="!isInvited ? 'cursor-pointer hover:bg-zinc-100 hover:dark:bg-zinc-800/70 transition': ''">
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
</template>

<style scoped>

</style>