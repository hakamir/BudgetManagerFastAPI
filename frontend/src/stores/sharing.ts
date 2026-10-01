import {defineStore} from "pinia";
import {ref} from "vue";
import {
  type SharingGroupOut,
  type SharingGroupWrite,
  userSharingGroupCreateRequest, userSharingGroupDeleteRequest,
  userSharingGroupsListRequest
} from "@api/sharing.ts";

export const useSharingStore = defineStore("sharing", () => {
  const sharingGroups = ref<SharingGroupOut[]>([]);

  const fetchSharingGroups = async () => {
    const res = await userSharingGroupsListRequest();
    sharingGroups.value = res.data;
  }

  const createSharingGroups = async (payload: SharingGroupWrite) => {
    await userSharingGroupCreateRequest(payload);
    await fetchSharingGroups();
  }

  const deleteSharingGroup = async (groupPublicId: string) => {
    await userSharingGroupDeleteRequest(groupPublicId);
    await fetchSharingGroups();
  }

const isOwner = (group: SharingGroupOut): boolean => {
  return group.members.some(
    (member) =>
      group.created_by_public_id === member.user_public_id && member.is_me
  )
}

  return {
    sharingGroups,
    isOwner,
    fetchSharingGroups,
    createSharingGroups,
    deleteSharingGroup
  };
});
