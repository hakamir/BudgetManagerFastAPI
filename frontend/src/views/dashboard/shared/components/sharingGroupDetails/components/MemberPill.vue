<script setup lang="ts">

import type {SharingClosureResidualOut, SharingMemberOut} from "@api/sharing.ts";

const props = defineProps<{
  member: SharingMemberOut | SharingClosureResidualOut | undefined
  memberName: string
  avatarUrl: string | null | undefined
  initials: string
}>()

const isMe = () => {
  if (props.member && 'is_me' in props.member) {
    return props.member.is_me
  } else {
    return false
  }
}

</script>

<template>
  <div class="flex items-center gap-2 rounded-full border border-zinc-200 py-1 pl-1 pr-3
              dark:border-white/10 "
        :class="isMe()
                ? 'bg-royalblue-100 text-royalblue-400 dark:bg-royalblue-900/50'
                : 'bg-white dark:bg-white/5'">
    <div class="flex h-6 w-6 shrink-0 items-center justify-center overflow-hidden rounded-full
                bg-zinc-200 text-[10px] font-semibold text-zinc-600 dark:bg-zinc-700 dark:text-zinc-300">
      <img v-if="avatarUrl"
           :src="avatarUrl"
           :alt="memberName"
           class="h-full w-full object-cover">
      <span v-else-if="member">
        {{ initials }}
      </span>
      <span v-else>?</span>
    </div>
    <span class="text-xs text-zinc-700 dark:text-zinc-300">
      {{ memberName }}
    </span>
  </div>
</template>

<style scoped>

</style>