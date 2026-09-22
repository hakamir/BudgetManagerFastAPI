<script setup lang="ts">
import {computed, onBeforeUnmount, onMounted, ref} from "vue";

export interface SelectOption {
  value: string
  label: string
}

const props = defineProps<{
  modelValue: string | undefined
  label?: string
  placeholder?: string
  searchable?: boolean
  options: SelectOption[]
  disabled?: boolean
}>()

const emit = defineEmits<{ "update:modelValue": [string] }>()

const opened = ref(false)
const search = ref("")
const root = ref<HTMLElement>()

const filtered = computed(() => {
  if (!props.searchable || search.value.trim() === "")
    return props.options
  return props.options.filter(o =>
      o.label.toLowerCase().includes(search.value.toLowerCase())
  )
})

const selected = computed(() =>
    props.options.find(o => o.value === props.modelValue)
)

const toggle = () => {
  opened.value = !opened.value
  if (opened.value)
    search.value = ""
}

const close = () => {
  opened.value = false
}

const select = (option: SelectOption) => {
  emit("update:modelValue", option.value)
  close()
}

const clickOutside = (event: MouseEvent) => {
  if (!root.value)
    return
  if (!root.value.contains(event.target as Node))
    close()

}

const onKey = (event: KeyboardEvent) => {
  if (!opened.value)
    return
  if (event.key === "Escape")
    close()
}

onMounted(() => {
  document.addEventListener("mousedown", clickOutside)
  document.addEventListener("keydown", onKey)
})

onBeforeUnmount(() => {
  document.removeEventListener("mousedown", clickOutside)
  document.removeEventListener("keydown", onKey)
})
</script>

<template>
  <div ref="root" class="flex flex-col gap-1.5 relative">
    <label v-if="label"
           class="text-sm font-medium text-zinc-700 dark:text-zinc-300">
      {{ label }}
    </label>
    <button type="button"
            @click="toggle"
            :disabled="disabled"
            class="flex items-center justify-between px-4 py-2.5 rounded-full border border-zinc-300
            dark:border-white/10 bg-white dark:bg-zinc-950/50 text-zinc-900 dark:text-white transition
            hover:enabled:border-royalblue-400 focus:outline-none focus:ring-2 focus:ring-royalblue-500
            disabled:opacity-50 disabled:cursor-not-allowed!">
      <span class="truncate">
        {{ selected?.label ?? placeholder ?? "Select..." }}
      </span>
      <svg v-if="!disabled" class="transition-transform duration-200"
           :class="{ 'rotate-180': opened }"
           width="18"
           height="18"
           viewBox="0 0 24 24"
           fill="none"
           stroke="currentColor"
           stroke-width="2">
        <polyline points="6 9 12 15 18 9"/>
      </svg>
    </button>
    <Transition enter-active-class="transition duration-150 ease-out"
                leave-active-class="transition duration-100 ease-in"
                enter-from-class="opacity-0 -translate-y-1"
                leave-to-class="opacity-0 -translate-y-1">
      <div v-if="opened"
           class="absolute top-full mt-2 w-full rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/90 dark:bg-zinc-900/90 backdrop-blur-xl shadow-2xl overflow-hidden z-50">
        <div v-if="searchable"
             class="p-3 border-b border-zinc-200 dark:border-white/5">
          <input v-model="search"
                 placeholder="Search..."
                 class="w-full rounded-full px-4 py-2 bg-zinc-100 dark:bg-zinc-950 border border-transparent focus:outline-none focus:ring-2 focus:ring-royalblue-500 text-zinc-900 dark:text-white"/>
        </div>
        <div class="max-h-64 overflow-y-auto p-2">
          <button v-for="option in filtered"
                  :key="option.value"
                  type="button"
                  @click="select(option)"
                  class="w-full rounded-xl px-4 py-2.5 flex items-center justify-between text-left transition hover:bg-zinc-100 dark:hover:bg-white/5">
            <span class="text-sm">
              {{ option.label }}
            </span>
            <svg v-if="option.value === modelValue"
                 width="18"
                 height="18"
                 viewBox="0 0 24 24"
                 fill="none"
                 stroke="currentColor"
                 stroke-width="2"
                 class="text-royalblue-500">

              <polyline points="20 6 9 17 4 12"/>
            </svg>
          </button>
          <p v-if="filtered.length === 0"
             class="text-center py-8 text-sm text-zinc-500">
            No result
          </p>
        </div>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
</style>