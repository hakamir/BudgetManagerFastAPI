<script setup lang="ts">
import {computed, ref} from 'vue'
import {formatMoney} from '@utils/format.ts'
import LucideDynamicIcon from '@components/icons/LucideDynamicIcon.vue'

type BreakdownItem = {
  category_group: { public_id: string; name: string }
  total: number
  percentage: number
  transaction_count: number
}

const props = withDefaults(
    defineProps<{
      items: BreakdownItem[]
      total: number
      centerCaption?: string
      maxSlices?: number
      othersLabel?: string
      colors?: string[]
      size?: number
      thickness?: number
    }>(),
    {
      centerCaption: 'Total',
      maxSlices: 5,
      othersLabel: 'Autres',
      colors: () => ['#2563eb', '#10b981', '#f97316', '#8b5cf6', '#ec4899', '#06b6d4', '#f59e0b', '#ef4444'],
      size: 176,
      thickness: 22,
    },
)

const emit = defineEmits<{
  (e: 'select-category-group', publicId: string): void
}>()

type Slice = {
  id: string
  label: string
  value: number
  percentage: number
  color: string
  isOthers: boolean
  subItems?: BreakdownItem[]
}

const OTHERS_ID = '__others__'
const OTHERS_COLOR = '#a1a1aa'

const slices = computed<Slice[]>(() => {
  const sorted = [...props.items].sort((a, b) => b.total - a.total)

  const toSlice = (item: BreakdownItem, i: number): Slice => ({
    id: item.category_group.public_id,
    label: item.category_group.name,
    value: item.total,
    percentage: item.percentage,
    color: props.colors[i % props.colors.length],
    isOthers: false,
  })

  if (sorted.length <= props.maxSlices) {
    return sorted.map(toSlice)
  }

  const head = sorted.slice(0, props.maxSlices - 1)
  const tail = sorted.slice(props.maxSlices - 1)

  return [
    ...head.map(toSlice),
    {
      id: OTHERS_ID,
      label: props.othersLabel,
      value: tail.reduce((s, it) => s + it.total, 0),
      percentage: tail.reduce((s, it) => s + it.percentage, 0),
      color: OTHERS_COLOR,
      isOthers: true,
      subItems: tail,
    },
  ]
})

const totalValue = computed(() => props.total || slices.value.reduce((s, sl) => s + sl.value, 0))

// --- géométrie du donut -------------------------------------------------------
const PAD = 8 // marge pour le "pop out" au survol
const viewSize = computed(() => props.size + PAD * 2)
const center = computed(() => viewSize.value / 2)
const outerR = computed(() => props.size / 2)
const innerR = computed(() => outerR.value - props.thickness)

const polar = (r: number, deg: number) => {
  const rad = ((deg - 90) * Math.PI) / 180
  return {x: center.value + r * Math.cos(rad), y: center.value + r * Math.sin(rad)}
}

const arcPath = (rOuter: number, rInner: number, startDeg: number, endDeg: number): string => {
  const largeArc = endDeg - startDeg > 180 ? 1 : 0
  const so = polar(rOuter, endDeg)
  const eo = polar(rOuter, startDeg)
  const si = polar(rInner, startDeg)
  const ei = polar(rInner, endDeg)
  return [
    `M ${so.x} ${so.y}`,
    `A ${rOuter} ${rOuter} 0 ${largeArc} 0 ${eo.x} ${eo.y}`,
    `L ${si.x} ${si.y}`,
    `A ${rInner} ${rInner} 0 ${largeArc} 1 ${ei.x} ${ei.y}`,
    'Z',
  ].join(' ')
}

const hoveredId = ref<string | null>(null)
const othersExpanded = ref(false)

const arcs = computed(() => {
  let cursor = 0
  return slices.value.map((sl) => {
    const fraction = totalValue.value > 0 ? sl.value / totalValue.value : 0
    const startDeg = cursor
    const endDeg = cursor + Math.min(fraction * 360, 359.999)
    cursor = endDeg
    const isActive = hoveredId.value === sl.id
    return {
      ...sl,
      startDeg,
      endDeg,
      path: arcPath(isActive ? outerR.value + 4 : outerR.value, innerR.value, startDeg, endDeg),
    }
  })
})

// --- tooltip --------------------------------------------------------------------
const containerRef = ref<HTMLElement | null>(null)
const tooltipPos = ref({x: 0, y: 0})

const onArcMove = (e: MouseEvent, id: string) => {
  hoveredId.value = id
  if (!containerRef.value) return
  const rect = containerRef.value.getBoundingClientRect()
  tooltipPos.value = {x: e.clientX - rect.left, y: e.clientY - rect.top}
}

const onArcLeave = () => {
  hoveredId.value = null
}

const hoveredSlice = computed(() => slices.value.find((s) => s.id === hoveredId.value) ?? null)

const tooltipStyle = computed(() => {
  const left = Math.min(Math.max(tooltipPos.value.x, 70), (containerRef.value?.clientWidth ?? 140) - 70)
  return {
    left: `${left}px`,
    top: `${Math.max(tooltipPos.value.y - 12, 0)}px`,
    transform: 'translate(-50%, -100%)',
  }
})

const handleSliceClick = (slice: Slice) => {
  if (slice.isOthers) {
    othersExpanded.value = !othersExpanded.value
    return
  }
  emit('select-category-group', slice.id)
}
</script>

<template>
  <div class="flex flex-col items-center gap-4">
    <div ref="containerRef" class="relative" :style="{width: `${viewSize}px`, height: `${viewSize}px`}">
      <svg :width="viewSize" :height="viewSize" class="block overflow-visible">
        <path
            v-for="arc in arcs"
            :key="arc.id"
            :d="arc.path"
            :fill="arc.color"
            class="stroke-white dark:stroke-zinc-900 cursor-pointer transition-all duration-200"
            stroke-width="2"
            :opacity="hoveredId && hoveredId !== arc.id ? 0.45 : 1"
            @mousemove="onArcMove($event, arc.id)"
            @mouseleave="onArcLeave"
            @click="handleSliceClick(arc)"
        />
      </svg>

      <div class="absolute inset-0 flex flex-col items-center justify-center pointer-events-none px-2 text-center">
        <span class="font-mono text-base font-semibold tabular-nums text-zinc-900 dark:text-white">
          {{ formatMoney(totalValue) }}
        </span>
        <span class="text-[11px] text-zinc-400 dark:text-zinc-500">{{ centerCaption }}</span>
      </div>

      <Transition
          enter-active-class="transition duration-100 ease-out"
          enter-from-class="opacity-0 scale-95"
          enter-to-class="opacity-100 scale-100"
          leave-active-class="transition duration-75 ease-in"
          leave-from-class="opacity-100 scale-100"
          leave-to-class="opacity-0 scale-95"
      >
        <div
            v-if="hoveredSlice"
            class="pointer-events-none absolute z-10 min-w-32 rounded-xl border border-zinc-200 dark:border-white/10
                   bg-white/95 dark:bg-zinc-900/95 backdrop-blur-xl shadow-lg px-3 py-2"
            :style="tooltipStyle"
        >
          <p class="flex items-center gap-1.5 text-xs font-medium text-zinc-900 dark:text-white truncate">
            <span class="w-2 h-2 rounded-full shrink-0" :style="{background: hoveredSlice.color}"/>
            {{ hoveredSlice.label }}
          </p>
          <p class="mt-0.5 font-mono text-xs tabular-nums text-zinc-500 dark:text-zinc-400">
            {{ formatMoney(hoveredSlice.value) }} · {{ hoveredSlice.percentage.toFixed(1) }} %
          </p>
        </div>
      </Transition>
    </div>

    <div class="w-full flex flex-col gap-1.5">
      <button
          v-for="slice in slices"
          :key="slice.id"
          type="button"
          class="flex items-center gap-2 rounded-lg -mx-1 px-1 py-1 text-left transition-colors"
          :class="hoveredId === slice.id ? 'bg-zinc-50 dark:bg-white/5' : 'hover:bg-zinc-50 dark:hover:bg-white/5'"
          @mouseenter="hoveredId = slice.id"
          @mouseleave="hoveredId = null"
          @click="handleSliceClick(slice)"
      >
        <span class="w-2 h-2 rounded-full shrink-0" :style="{background: slice.color}"/>
        <span class="min-w-0 flex-1 truncate text-xs text-zinc-700 dark:text-zinc-300">{{ slice.label }}</span>
        <span class="font-mono text-xs tabular-nums text-zinc-900 dark:text-white">{{ formatMoney(slice.value) }}</span>
        <span class="font-mono text-[11px] tabular-nums text-zinc-400 dark:text-zinc-500 w-11 text-right">
          {{ slice.percentage.toFixed(1) }} %
        </span>
        <LucideDynamicIcon
            v-if="slice.isOthers"
            name="chevron-down"
            :size="13"
            class-name="text-zinc-400 dark:text-zinc-500 transition-transform duration-200 shrink-0"
            :style="{transform: othersExpanded ? 'rotate(180deg)' : 'rotate(0deg)'}"
        />
      </button>
    </div>

    <Transition
        enter-active-class="transition duration-150 ease-out"
        enter-from-class="opacity-0 -translate-y-1"
        enter-to-class="opacity-100 translate-y-0"
        leave-active-class="transition duration-100 ease-in"
        leave-from-class="opacity-100 translate-y-0"
        leave-to-class="opacity-0 -translate-y-1"
    >
      <div
          v-if="othersExpanded"
          class="w-full flex flex-col gap-1 rounded-lg bg-zinc-50 dark:bg-white/5 p-2"
      >
        <div
            v-for="item in slices.find((s) => s.isOthers)?.subItems"
            :key="item.category_group.public_id"
            class="flex items-center gap-2 rounded-md px-1 py-1 cursor-pointer hover:bg-white dark:hover:bg-white/5 transition-colors"
            @click="emit('select-category-group', item.category_group.public_id)"
        >
          <span class="w-1.5 h-1.5 rounded-full shrink-0 bg-zinc-300 dark:bg-zinc-600"/>
          <span class="min-w-0 flex-1 truncate text-[11px] text-zinc-500 dark:text-zinc-400">
            {{ item.category_group.name }}
          </span>
          <span class="font-mono text-[11px] tabular-nums text-zinc-700 dark:text-zinc-300">
            {{ formatMoney(item.total) }}
          </span>
          <span class="font-mono text-[10px] tabular-nums text-zinc-400 dark:text-zinc-500 w-9 text-right">
            {{ item.percentage.toFixed(1) }} %
          </span>
        </div>
      </div>
    </Transition>

    <p v-if="!slices.length" class="text-sm text-zinc-400 dark:text-zinc-500 py-4">
      Aucune donnée pour cette période.
    </p>
  </div>
</template>