<script setup lang="ts">
import {ref, computed, watch, nextTick} from 'vue'
import type {Category, CategoryGroupWithCategories} from '@api/category.ts'
import LucideDynamicIcon from "@components/icons/LucideDynamicIcon.vue";
import {Shapes, ChevronDown} from "@lucide/vue"

const props = defineProps<{
  modelValue: string | null
  groups: CategoryGroupWithCategories[]
  accent: 'expense' | 'income'
  placeholder?: string
  disabled?: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: string | null]
}>()

const open = ref(false)
const triggerEl = ref<HTMLElement | null>(null)
const panelEl = ref<HTMLElement | null>(null)
const position = ref({top: 0, left: 0})

const PANEL_WIDTH = 420
const PANEL_HEIGHT = 320

// --- selection lookup -------------------------------------------------

const groupOf = (categoryId: string | null) =>
    props.groups.find((g) => g.categories.some((c) => c.public_id === categoryId)) ?? null

const selectedCategory = computed<Category | null>(() => {
  const group = groupOf(props.modelValue)
  return group?.categories.find((c) => c.public_id === props.modelValue) ?? null
})

// --- master (group) / detail (categories) pane -------------------------

const activeGroupId = ref<string | null>(null)

const activeGroup = computed(
    () => props.groups.find((g) => g.public_id === activeGroupId.value) ?? null,
)

const selectCategory = (categoryId: string) => {
  emit('update:modelValue', categoryId)
  open.value = false
}

// --- open / close + positioning ----------------------------------------

const updatePosition = () => {
  if (!triggerEl.value) return
  const rect = triggerEl.value.getBoundingClientRect()
  const spaceBelow = window.innerHeight - rect.bottom
  const openUpward = spaceBelow < PANEL_HEIGHT + 12 && rect.top > PANEL_HEIGHT + 12

  const left = Math.min(rect.left, window.innerWidth - PANEL_WIDTH - 16)

  position.value = {
    top: openUpward ? rect.top - PANEL_HEIGHT - 8 : rect.bottom + 8,
    left: Math.max(16, left),
  }
}

const onOutsideEvent = (e: MouseEvent) => {
  const target = e.target as Node
  if (triggerEl.value?.contains(target) || panelEl.value?.contains(target)) return
  open.value = false
}

const onReposition = () => {
  if (open.value) updatePosition()
}

const toggle = () => {
  if (open.value) {
    open.value = false
    return
  }
  activeGroupId.value = groupOf(props.modelValue)?.public_id ?? props.groups[0]?.public_id ?? null

  keyboardPane.value = 'groups'
  const groupIndex = activeGroupIndex.value
  keyboardIndex.value = groupIndex >= 0 ? groupIndex : 0

  updatePosition()
  open.value = true
  nextTick(() => {
    document.addEventListener('click', onOutsideEvent, {capture: true})
    window.addEventListener('resize', onReposition)
    window.addEventListener('scroll', onReposition, {capture: true})
  })
}

watch(open, (isOpen) => {
  if (!isOpen) {
    document.removeEventListener('click', onOutsideEvent, {capture: true})
    window.removeEventListener('resize', onReposition)
    window.removeEventListener('scroll', onReposition, {capture: true})
  }
})

const accentClasses = computed(() =>
    props.accent === 'expense'
        ? {
          selected: 'border-orange-500/40 bg-orange-500/10 text-orange-700 dark:text-orange-300',
          hover: 'hover:bg-orange-100 hover:border-orange-300 dark:hover:bg-orange-800/20 dark:hover:border-orange-800/70',
          activeGroup: 'bg-orange-500/10 text-orange-700 dark:text-orange-300',
        }
        : {
          selected: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300',
          hover: 'hover:bg-emerald-100 hover:border-emerald-300 dark:hover:bg-emerald-800/20 dark:hover:border-emerald-800/70',
          activeGroup: 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-300',
        },
)


type KeyboardPane = 'groups' | 'categories'

const keyboardPane = ref<KeyboardPane>('groups')
const keyboardIndex = ref(0)

const activeGroupIndex = computed(() =>
    props.groups.findIndex((group) => group.public_id === activeGroupId.value),
)

const keyboardCategories = computed(() =>
    activeGroup.value?.categories ?? [],
)

const handleKeydown = (event: KeyboardEvent) => {
  if (!open.value) return

  switch (event.key) {
    case 'ArrowDown':
      event.preventDefault()
      moveKeyboardSelection(1)
      break

    case 'ArrowUp':
      event.preventDefault()
      moveKeyboardSelection(-1)
      break

    case 'ArrowRight':
      event.preventDefault()
      enterCategories()
      break

    case 'ArrowLeft':
      event.preventDefault()
      enterGroups()
      break

    case 'Enter':
      event.preventDefault()
      selectKeyboardItem()
      break

    case 'Escape':
      event.preventDefault()
      open.value = false
      triggerEl.value?.focus()
      break
  }
}

const moveKeyboardSelection = (direction: 1 | -1) => {
  if (keyboardPane.value === 'groups') {
    if (props.groups.length === 0) return

    const current = activeGroupIndex.value >= 0
        ? activeGroupIndex.value
        : 0

    const next = Math.max(
        0,
        Math.min(props.groups.length - 1, current + direction),
    )

    activeGroupId.value = props.groups[next].public_id
    keyboardIndex.value = next
    return
  }

  if (keyboardCategories.value.length === 0) return

  keyboardIndex.value = Math.max(
      0,
      Math.min(
          keyboardCategories.value.length - 1,
          keyboardIndex.value + direction,
      ),
  )
}

const enterCategories = () => {
  if (!activeGroup.value) return

  keyboardPane.value = 'categories'

  const selectedIndex = activeGroup.value.categories.findIndex(
      (category) => category.public_id === props.modelValue,
  )

  keyboardIndex.value = selectedIndex >= 0 ? selectedIndex : 0
}

const enterGroups = () => {
  keyboardPane.value = 'groups'

  const index = activeGroupIndex.value

  keyboardIndex.value = index >= 0 ? index : 0
}

const selectKeyboardItem = () => {
  if (keyboardPane.value === 'groups') {
    const group = props.groups[keyboardIndex.value]
    if (!group) return

    activeGroupId.value = group.public_id

    // On ne ferme surtout pas le menu.
    // Enter sur un groupe = sélectionner le groupe actif.
    return
  }

  const category = keyboardCategories.value[keyboardIndex.value]
  if (!category) return

  selectCategory(category.public_id)
}

const keyboardGroupId = computed(() => {
  if (keyboardPane.value !== 'groups') return null
  return props.groups[keyboardIndex.value]?.public_id ?? null
})

const keyboardCategoryId = computed(() => {
  if (keyboardPane.value !== 'categories') return null
  return keyboardCategories.value[keyboardIndex.value]?.public_id ?? null
})

const hoverGroup = (groupId: string) => {
  activeGroupId.value = groupId

  if (keyboardPane.value === 'groups') {
    const index = props.groups.findIndex(
        (group) => group.public_id === groupId,
    )

    if (index >= 0) {
      keyboardIndex.value = index
    }
  }
}
</script>

<template>
  <div class="relative inline-block">
    <button
        ref="triggerEl"
        type="button"
        @click.stop="toggle"
        @keydown="handleKeydown"
        :disabled="disabled"
        class="flex items-center gap-1.5 pl-2 pr-2.5 py-1.5 rounded-full text-xs font-medium border transition-all
        duration-150 w-full sm:w-auto disabled:cursor-not-allowed!"
        :class="
        selectedCategory
          ? accentClasses.selected
          : 'border-zinc-200 dark:border-white/10 bg-white dark:bg-white/5 text-zinc-500 dark:text-zinc-400 hover:border-zinc-300'
      "
    >
      <LucideDynamicIcon v-if="!disabled && selectedCategory?.icon?.src" :name="selectedCategory?.icon?.src" :size="14"/>
      <Shapes v-else :size="14"/>
      {{ selectedCategory?.name ?? (placeholder ?? 'Category') }}
      <ChevronDown :size="12" class="text-zinc-400"/>
    </button>

    <Teleport to="body">
      <Transition
          enter-active-class="transition duration-100 ease-out"
          enter-from-class="opacity-0 scale-95"
          enter-to-class="opacity-100 scale-100"
          leave-active-class="transition duration-75 ease-in"
          leave-from-class="opacity-100 scale-100"
          leave-to-class="opacity-0 scale-95"
      >
        <div
            v-if="open"
            ref="panelEl"
            class="fixed z-50 flex rounded-xl border border-zinc-200 dark:border-white/10
                 bg-white dark:bg-zinc-900 shadow-2xl overflow-hidden"
            :style="{ top: `${position.top}px`, left: `${position.left}px`, width: `${PANEL_WIDTH}px`, height: `${PANEL_HEIGHT}px` }"
        >
          <!-- Master: groups -->
          <div
              class="w-36 shrink-0 overflow-y-auto border-r border-zinc-100 dark:border-white/5 p-1.5 flex flex-col gap-0.5">
            <button
                v-for="group in groups"
                :key="group.public_id"
                type="button"
                @click.stop="activeGroupId = group.public_id"
                @mouseenter="hoverGroup(group.public_id)"
                class="flex items-center gap-1.5 px-2 py-1.5 rounded-lg text-xs font-medium text-left transition truncate"
                :class="
                activeGroupId === group.public_id
                  ? accentClasses.activeGroup
                  : keyboardGroupId === group.public_id
                  ? 'bg-zinc-100 dark:bg-white/10'
                  : 'text-zinc-600 dark:text-zinc-400 hover:bg-zinc-100 dark:hover:bg-white/5'
              "
            >
              <LucideDynamicIcon v-if="group.icon" :name="group.icon.src" :size="13" class-name="shrink-0"/>
              <span class="truncate">{{ group.name }}</span>
            </button>

            <p v-if="groups.length === 0" class="text-xs text-zinc-400 text-center py-4 px-1">
              Aucun groupe.
            </p>
          </div>

          <!-- Detail: categories of the active group -->
          <div class="flex-1 overflow-y-auto p-2.5">
            <div v-if="activeGroup" class="flex flex-wrap content-start gap-1.5">
              <button
                  v-for="category in activeGroup.categories"
                  :key="category.public_id"
                  type="button"
                  @click.stop="selectCategory(category.public_id)"
                  class="flex items-center gap-1.5 pl-2 pr-3 py-1.5 rounded-full text-xs font-medium border transition"
                  :class="
                  modelValue === category.public_id
                    ? accentClasses.selected
                    : keyboardCategoryId === category.public_id
                    ? 'bg-zinc-100 dark:bg-white/10 border-zinc-300 dark:border-white/20'
                    : `border-zinc-200 dark:border-white/10 text-zinc-600 dark:text-zinc-400 ${accentClasses.hover}`
                "
              >
                <LucideDynamicIcon v-if="category.icon" :name="category.icon.src" :size="14"/>
                {{ category.name }}
              </button>

              <p v-if="activeGroup.categories.length === 0" class="text-xs text-zinc-400 py-4 px-1">
                Aucune catégorie dans ce groupe.
              </p>
            </div>
          </div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>