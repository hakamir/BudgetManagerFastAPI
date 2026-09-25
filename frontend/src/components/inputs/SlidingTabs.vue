<script setup lang="ts" generic="T extends string">
import {nextTick, ref, watch, onMounted, onUnmounted} from 'vue'

/**
 * Generic item displayed as a tab.
 *
 * `id` is used for selection/identity, `label` is the displayed text.
 */
export interface SlidingTabItem<T extends string> {
  id: T
  label: string
}

interface Props {
  /** List of tabs to render. */
  items: SlidingTabItem<T>[]
  /** Currently selected tab id (v-model). */
  modelValue?: string
  /** Text shown when `items` is empty. */
  emptyLabel?: string
}

const props = withDefaults(defineProps<Props>(), {
  modelValue: undefined,
  emptyLabel: 'No items',
})

const emit = defineEmits<{
  'update:modelValue': [id: T]
}>()

// --- TABS CONTAINER / ACTIVE HIGHLIGHT -------------------------------------------------- //

/**
 * Container holding the tabs.
 *
 * Used as the target of the ResizeObserver.
 */
const tabsContainer = ref<HTMLElement | null>(null)

/**
 * DOM references for each tab, indexed by item id.
 *
 * These references are used to position the active indicator.
 */
const tabRefs = ref<Record<string, HTMLElement | null>>({})

/**
 * Stores the DOM reference of a tab.
 *
 * Used from the template through a function ref.
 */
const setTabRef = (id: T, el: Element | null) => {
  tabRefs.value[id] = el as HTMLElement | null
}

/**
 * Dynamic style of the active indicator (sliding pill).
 *
 * `transform` controls its horizontal position,
 * `width` controls its width,
 * `opacity` controls its visibility.
 */
const highlightStyle = ref({transform: 'translateX(0px)', width: '0px', opacity: 0})

/**
 * Recalculates the position and width of the active indicator
 * based on the currently selected tab.
 *
 * If the tab is not yet available in the DOM, the indicator is hidden.
 */
const updateHighlight = () => {
  const el = props.modelValue ? tabRefs.value[props.modelValue] : null
  if (!el) {
    highlightStyle.value = {...highlightStyle.value, opacity: 0}
    return
  }
  highlightStyle.value = {
    transform: `translateX(${el.offsetLeft}px)`,
    width: `${el.offsetWidth}px`,
    opacity: 1,
  }
}

/**
 * Recalculates the active indicator after the selected tab changes.
 *
 * nextTick is required because the DOM must be updated before
 * the tab dimensions can be measured correctly.
 */
watch(() => props.modelValue, () => nextTick(updateHighlight))

/**
 * Recalculates the active indicator when the item list changes,
 * for example, when tabs are added or removed.
 */
watch(() => props.items, () => nextTick(updateHighlight), {deep: true})

/**
 * Observes changes to the tabs container dimensions.
 *
 * This allows the indicator to be repositioned when tab widths
 * or positions change without the selected tab changing.
 */
let resizeObserver: ResizeObserver | null = null

const selectTab = (id: T) => {
  emit('update:modelValue', id)
}

onMounted(async () => {
  await nextTick(updateHighlight)
  resizeObserver = new ResizeObserver(() => updateHighlight())
  if (tabsContainer.value) resizeObserver.observe(tabsContainer.value)
})

onUnmounted(() => {
  resizeObserver?.disconnect()
})

defineExpose({updateHighlight})
</script>

<template>
  <div
      ref="tabsContainer"
      class="relative flex items-center gap-1 p-1 rounded-full bg-zinc-100 dark:bg-white/5 overflow-x-auto"
  >
    <!-- Sliding pill: positioned under the buttons, transform/width transition -->
    <div
        class="absolute top-1 left-0 h-[calc(100%-0.5rem)] rounded-full bg-blue-600 dark:bg-blue-800 shadow-sm
             transition-[transform,width] duration-300 ease-out"
        :style="highlightStyle"
    />

    <button
        v-for="item in items"
        :key="item.id"
        :ref="(el) => setTabRef(item.id, el as Element | null)"
        type="button"
        @click="selectTab(item.id)"
        class="relative z-10 flex items-center gap-2 px-3.5 py-1.5 rounded-full text-sm font-medium
             whitespace-nowrap transition-colors duration-200"
        :class="
        modelValue === item.id
          ? 'text-white'
          : 'text-zinc-500 dark:text-zinc-400 hover:text-zinc-700 dark:hover:text-zinc-200'
      "
    >
      <slot name="item" :item="item">
        {{ item.label }}
      </slot>
    </button>

    <p v-if="items.length === 0" class="text-xs text-zinc-400 px-3 py-1.5">
      {{ emptyLabel }}
    </p>
  </div>
</template>

<style scoped>
</style>