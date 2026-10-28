<script setup lang="ts">
import type {SharingGroupOut, SharingMemberOut} from "@api/sharing.ts";
import {computed} from "vue";

const props = defineProps<{
  group: SharingGroupOut
  getMemberName: (member: SharingMemberOut | undefined) => string
  getInitials: (member: SharingMemberOut) => string
}>()

const allMemberExceptLeftOnes = computed(() => props.group.members.filter(member => member.status !== 'left'))
</script>

<template>
<div class="flex items-center gap-3 border-b border-zinc-200 px-4 py-3 dark:border-zinc-800">
        <div class="flex -space-x-2">
          <div v-for="member in allMemberExceptLeftOnes"
               :key="member.user_public_id"
               :title="getMemberName(member)"
               class="flex h-8 w-8 items-center justify-center overflow-hidden rounded-full border-2
               bg-zinc-100 text-[10px] font-semibold text-zinc-500  dark:bg-zinc-800
               dark:text-zinc-400"
               :class="member.status === 'invited' ? 'border-amber-600/50 dark:border-amber-400/50' : 'border-blue-500 dark:border-blue-900'">
            <img v-if="member.avatar_url"
                 :src="member.avatar_url"
                 :alt="getMemberName(member)"
                 class="h-full w-full object-cover">

            <span v-else>{{ getInitials(member) }}</span>
          </div>
        </div>

        <div class="min-w-0 text-xs">
          <span class="text-zinc-500 dark:text-zinc-400">Members</span>
          <span class="ml-1 font-medium text-blue-700 dark:text-blue-300">
            {{ group.members.filter((member) => member.status === "active").length }} active
          </span>
          <span v-if="group.members.some((member) => member.status === 'invited')"
                class="ml-2">
            ·
          </span>
          <span v-if="group.members.some((member) => member.status === 'invited')"
                class="ml-2 text-amber-600 dark:text-amber-400">
            {{ group.members.filter((member) => member.status === "invited").length }} invited
          </span>
        </div>
      </div>
</template>