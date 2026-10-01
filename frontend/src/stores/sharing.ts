import {defineStore} from "pinia";
import {ref} from "vue";
import {type SharingGroupOut, userSharingGroupsRequest} from "@api/sharing.ts";

export const useSharingStore = defineStore("sharing", () => {
  const sharingGroups = ref<SharingGroupOut[]>([]);

  const fetchSharingGroups = async () => {
    const res = await userSharingGroupsRequest();
    sharingGroups.value = res.data;
  }

  return {sharingGroups, fetchSharingGroups};
});
