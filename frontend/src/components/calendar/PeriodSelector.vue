<script setup lang="ts">
import {computed, ref} from "vue";
import {useI18n} from "vue-i18n";
import {CalendarDays, ChevronDown, ChevronRight, ChevronUp} from "@lucide/vue";
import {useCalendarPosition} from "@composables/calendar/useCalendarPosition";
import {getMonthLabels, formatDisplayMonth} from "@composables/calendar/calendarLocale";
import {getLocale} from "@utils/locale.ts";

const props = withDefaults(
    defineProps<{
      bookedFrom?: string | null;
      bookedTo?: string | null;
      locale?: string;
      disabled?: boolean;
      width?: string;
    }>(),
    {
      bookedFrom: null,
      bookedTo: null,
      disabled: false,
      width: "13rem",
    }
);

const emit = defineEmits<{
  "update:bookedFrom": [value: string | null];
  "update:bookedTo": [value: string | null];
  "change": [payload: { bookedFrom: string; bookedTo: string }];
}>();

const {t} = useI18n();

const locale = computed(() => props.locale ?? getLocale());

const triggerRef = ref<HTMLElement | null>(null);
const popoverRef = ref<HTMLElement | null>(null);

const {isOpen, position, toggle, close} = useCalendarPosition(
    triggerRef,
    popoverRef
);

type ViewMode = "presets" | "custom";
const viewMode = ref<ViewMode>("presets");

/**
 * Format a local Date as YYYY-MM-DD.
 *
 * Using local date components instead of toISOString() avoids
 * timezone-related date shifts.
 */
const formatDateKey = (date: Date): string => {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");

  return `${year}-${month}-${day}`;
};

const parseDateKey = (value: string | null | undefined): Date | null => {
  if (!value) return null;

  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!match) return null;

  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);

  const date = new Date(year, month - 1, day);

  if (date.getFullYear() !== year || date.getMonth() !== month - 1 || date.getDate() !== day) return null;

  return date;
};

const startOfMonth = (date: Date): Date =>
    new Date(date.getFullYear(), date.getMonth(), 1);

const endOfMonth = (date: Date): Date =>
    new Date(date.getFullYear(), date.getMonth() + 1, 0);

const addMonths = (date: Date, amount: number): Date =>
    new Date(date.getFullYear(), date.getMonth() + amount, 1);

const startOfQuarter = (date: Date): Date =>
    new Date(date.getFullYear(), Math.floor(date.getMonth() / 3) * 3, 1);

const endOfQuarter = (date: Date): Date =>
    new Date(date.getFullYear(), Math.floor(date.getMonth() / 3) * 3 + 3, 0);

const startOfYear = (date: Date): Date =>
    new Date(date.getFullYear(), 0, 1);

const endOfYear = (date: Date): Date =>
    new Date(date.getFullYear(), 11, 31);

type Preset = {
  id: string;
  label: string;
  range: () => { from: Date; to: Date };
};

const presets: Preset[] = [
  {
    id: "this-month",
    label: t("common.date.period.month.current"),
    range: () => {
      const now = new Date();
      return {
        from: startOfMonth(now),
        to: endOfMonth(now),
      };
    },
  },
  {
    id: "last-month",
    label: t("common.date.period.month.previous"),
    range: () => {
      const date = addMonths(new Date(), -1);
      return {
        from: startOfMonth(date),
        to: endOfMonth(date),
      };
    },
  },
  {
    id: "last-3",
    label: t("common.date.period.month.lastThree"),
    range: () => {
      const now = new Date();
      return {
        from: startOfMonth(addMonths(now, -2)),
        to: endOfMonth(now),
      };
    },
  },
  {
    id: "last-6",
    label: t("common.date.period.month.lastSix"),
    range: () => {
      const now = new Date();
      return {
        from: startOfMonth(addMonths(now, -5)),
        to: endOfMonth(now),
      };
    },
  },
  {
    id: "this-quarter",
    label: t("common.date.period.quarter.current"),
    range: () => {
      const now = new Date();
      return {
        from: startOfQuarter(now),
        to: endOfQuarter(now),
      };
    },
  },
  {
    id: "this-year",
    label: t("common.date.period.year.current"),
    range: () => {
      const now = new Date();
      return {from: startOfYear(now), to: endOfYear(now)};
    },
  },
  {
    id: "last-year",
    label: t("common.date.period.year.previous"),
    range: () => {
      const year = new Date().getFullYear() - 1;
      return {from: new Date(year, 0, 1), to: new Date(year, 11, 31)};
    },
  },
];

const activePresetId = computed(() => {
  if (!props.bookedFrom || !props.bookedTo) {
    return null;
  }

  return (
      presets.find((preset) => {
        const {from, to} = preset.range();
        return (formatDateKey(from) === props.bookedFrom && formatDateKey(to) === props.bookedTo);
      })?.id ?? null
  );
});

const applyRange = (from: Date, to: Date) => {
  const fromKey = formatDateKey(from);
  const toKey = formatDateKey(to);

  emit("update:bookedFrom", fromKey);
  emit("update:bookedTo", toKey);
  emit("change", {bookedFrom: fromKey, bookedTo: toKey});
  close();
};

const applyPreset = (preset: Preset) => {
  const {from, to} = preset.range();
  applyRange(from, to);
};

const handleToggle = () => {
  if (props.disabled) return;
  toggle();
  if (isOpen.value) {
    viewMode.value = "presets";
  }
};

const displayedYear = ref(new Date().getFullYear());
const monthLabels = computed(() => getMonthLabels(locale.value, "short"));
const headerLabel = computed(() => String(displayedYear.value));

const today = new Date();
const todayMonthKey = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}`;

const months = computed(() =>
    monthLabels.value.map((label, index) => {
      const date = new Date(displayedYear.value, index, 1);
      return {label, key: `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`,};
    })
);

const pendingStart = ref<string | null>(null);

const openCustom = () => {
  const currentFrom = parseDateKey(props.bookedFrom);

  displayedYear.value =
      currentFrom?.getFullYear() ??
      new Date().getFullYear();

  pendingStart.value = null;
  viewMode.value = "custom";
};

const backToPresets = () => {
  viewMode.value = "presets";
};

const monthKeyToStartDate = (key: string): Date | null => {
  const match = /^(\d{4})-(\d{2})$/.exec(key);

  if (!match) return null;

  const year = Number(match[1]);
  const month = Number(match[2]);

  if (month < 1 || month > 12) {
    return null;
  }

  return new Date(year, month - 1, 1);
};

const monthKeyToEndDate = (key: string): Date | null => {
  const start = monthKeyToStartDate(key);
  if (!start) return null;
  return endOfMonth(start);
};

const selectMonth = (key: string) => {
  if (!pendingStart.value) {
    pendingStart.value = key;
    return;
  }

  const firstKey = pendingStart.value <= key
      ? pendingStart.value
      : key;

  const secondKey = pendingStart.value <= key
      ? key
      : pendingStart.value;

  const from = monthKeyToStartDate(firstKey);
  const to = monthKeyToEndDate(secondKey);

  if (!from || !to) {
    pendingStart.value = null;
    return;
  }

  applyRange(from, to);
  pendingStart.value = null;
};

const handleNavigateYear = (direction: -1 | 1) => displayedYear.value += direction;

const isBoundary = (key: string) => {
  const from = parseDateKey(props.bookedFrom);
  const to = parseDateKey(props.bookedTo);

  const fromMonth = from
      ? `${from.getFullYear()}-${String(from.getMonth() + 1).padStart(2, "0")}`
      : null;

  const toMonth = to
      ? `${to.getFullYear()}-${String(to.getMonth() + 1).padStart(2, "0")}`
      : null;

  return (key === pendingStart.value || key === fromMonth || key === toMonth);
};

const isInRange = (key: string) => {
  const from =
      pendingStart.value ??
      (parseDateKey(props.bookedFrom)
          ? `${parseDateKey(props.bookedFrom)!.getFullYear()}-${String(parseDateKey(props.bookedFrom)!.getMonth() + 1).padStart(2, "0")}`
          : null);

  const toDate = parseDateKey(props.bookedTo);

  const to = toDate
      ? `${toDate.getFullYear()}-${String(toDate.getMonth() + 1).padStart(2, "0")}`
      : null;

  if (!from || !to) return false;

  return key > from && key < to;
};

const triggerLabel = computed(() => {
  if (activePresetId.value) return presets.find((preset) => preset.id === activePresetId.value)!.label;

  const from = parseDateKey(props.bookedFrom);
  if (!from) return "Select a period";
  const fromLabel = formatDisplayMonth(from, locale.value);

  const to = parseDateKey(props.bookedTo);
  if (!to) return fromLabel;
  if (from.getFullYear() === to.getFullYear() && from.getMonth() === to.getMonth()) return fromLabel;

  return `${fromLabel} → ${formatDisplayMonth(to, locale.value)}`;
});

defineExpose({close});
</script>

<template>
  <div ref="triggerRef" class="relative w-fit">
    <button type="button"
            :disabled="disabled"
            @click="handleToggle"
            :style="{width}"
            class="flex items-center justify-between gap-2 shrink-0 rounded-lg border border-zinc-200
            dark:border-white/10 bg-white dark:bg-white/5 px-2.5 py-1.5 text-xs font-medium text-zinc-700
            dark:text-zinc-300 outline-none transition hover:border-zinc-300 dark:hover:border-white/20
            focus:border-orange-400 dark:focus:border-orange-500/50 focus:ring-2 focus:ring-orange-500/10
            disabled:opacity-50 disabled:cursor-not-allowed">
      <span class="flex items-center gap-1.5 truncate capitalize">
        <CalendarDays :size="14" class="text-zinc-400 shrink-0"/>
        {{ triggerLabel }}
      </span>

      <ChevronDown :size="14" class="text-zinc-400 shrink-0"/>
    </button>
  </div>

  <Teleport to="body">
    <Transition
        enter-active-class="transition duration-150 ease-out"
        enter-from-class="opacity-0 scale-95 -translate-y-1"
        enter-to-class="opacity-100 scale-100 translate-y-0"
        leave-active-class="transition duration-100 ease-in"
        leave-from-class="opacity-100 scale-100 translate-y-0"
        leave-to-class="opacity-0 scale-95 -translate-y-1">
      <div v-if="isOpen"
           ref="popoverRef"
           class="fixed z-9999 w-64 rounded-2xl border border-zinc-200 dark:border-white/10 bg-white/95
           dark:bg-zinc-900/95 backdrop-blur-xl shadow-2xl p-2"
           :style="position">
        <!-- Presets -->
        <div v-if="viewMode === 'presets'" class="flex flex-col">
          <button v-for="preset in presets"
                  :key="preset.id"
                  type="button"
                  @click="applyPreset(preset)"
                  class="flex items-center justify-between px-3 py-2 rounded-lg
                     text-xs text-left transition"
                  :class="
                activePresetId === preset.id
                  ? 'bg-orange-500 text-white font-semibold'
                  : 'text-zinc-700 dark:text-zinc-300 hover:bg-orange-100 dark:hover:bg-orange-500/15'">
            {{ preset.label }}
          </button>

          <div class="my-1 border-t border-zinc-100 dark:border-white/5"/>

          <button type="button"
                  @click="openCustom"
                  class="flex items-center justify-between px-3 py-2 rounded-lg
                     text-xs text-left transition"
                  :class="
                !activePresetId && bookedFrom
                  ? 'bg-orange-100 dark:bg-orange-500/15 text-zinc-900 dark:text-white font-medium'
                  : 'text-zinc-700 dark:text-zinc-300 hover:bg-orange-100 dark:hover:bg-orange-500/15'">
            {{ t('common.date.period.custom') }}
            <ChevronRight :size="14" class="text-zinc-400"/>
          </button>
        </div>

        <!-- Custom month selector -->
        <div v-else class="p-2">
          <div class="flex items-center justify-between mb-3">
            <button type="button"
                    @click="backToPresets"
                    class="flex items-center justify-center w-7 h-7 rounded-lg
                       text-zinc-500 dark:text-zinc-400
                       hover:bg-zinc-100 dark:hover:bg-white/10
                       hover:text-zinc-900 dark:hover:text-white transition"
            >
              <ChevronRight :size="16"/>
            </button>

            <span class="text-sm font-semibold text-zinc-900 dark:text-white">
              {{ headerLabel }}
            </span>

            <div class="flex items-center gap-0.5">
              <button type="button"
                      @click="handleNavigateYear(-1)"
                      class="flex items-center justify-center w-6 h-6 rounded-lg
                         text-zinc-500 dark:text-zinc-400
                         hover:bg-zinc-100 dark:hover:bg-white/10 transition"
              >
                <ChevronUp :size="14"/>
              </button>

              <button type="button"
                      @click="handleNavigateYear(1)"
                      class="flex items-center justify-center w-6 h-6 rounded-lg
                         text-zinc-500 dark:text-zinc-400
                         hover:bg-zinc-100 dark:hover:bg-white/10 transition"
              >
                <ChevronDown :size="14"/>
              </button>
            </div>
          </div>

          <div class="grid grid-cols-3 gap-2">
            <button
                v-for="month in months"
                :key="month.key"
                type="button"
                @click="selectMonth(month.key)"
                class="flex items-center justify-center h-10 rounded-lg
                       text-xs capitalize transition-all duration-100"
                :class="[
                  isBoundary(month.key)
                    ? 'bg-orange-500 text-white font-semibold hover:bg-orange-500'
                    : isInRange(month.key)
                      ? 'bg-orange-100 dark:bg-orange-500/15 text-zinc-700 dark:text-zinc-300'
                      : 'text-zinc-700 dark:text-zinc-300 hover:bg-orange-100 dark:hover:bg-orange-500/15',

                  month.key === todayMonthKey &&
                  !isBoundary(month.key)
                    ? 'font-semibold text-orange-600 dark:text-orange-400'
                    : '',
                ]"
            >
              {{ month.label }}
            </button>
          </div>
          <p v-if="pendingStart" class="mb-2 text-[11px] text-orange-600 dark:text-orange-400">
            Choose end month
          </p>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
