<script setup lang="ts">
import WeekCalendar from "@components/calendar/WeekCalendar.vue";
import YearCalendar from "@components/calendar/YearCalendar.vue";
import DayCalendar from "@components/calendar/DayCalendar.vue";
import MonthCalendar from "@components/calendar/MonthCalendar.vue";
import type {Granularity} from "@api/analytics.ts";
import type {CalendarRangeChangePayload} from "@composables/calendar/useCalendarRange.ts";


withDefaults(
    defineProps<{
      granularity?: Granularity
      closeOnSelect?: boolean
      width?: string
    }>(),
    {
      granularity: 'day',
    },
)

const bookedFrom = defineModel<string | null>('bookedFrom')
const bookedTo = defineModel<string | null>('bookedTo')

const emit = defineEmits<{
  'change': [payload: CalendarRangeChangePayload]
}>()

const onDateRangeChange = (payload: CalendarRangeChangePayload) => {
  emit('change', payload)
}

</script>


<template>
  <DayCalendar v-if="granularity === 'day'"
               :range="true"
               v-model:booked-from="bookedFrom"
               v-model:booked-to="bookedTo"
               @change="onDateRangeChange"
               :close-on-select="closeOnSelect"
               :width="width"
  />

  <WeekCalendar v-else-if="granularity === 'week'"
                :range="true"
                v-model:booked-from="bookedFrom"
                v-model:booked-to="bookedTo"
                @change="onDateRangeChange"
                :close-on-select="closeOnSelect"
                :width="width"
  />


  <MonthCalendar v-else-if="granularity === 'month'"
                 :range="true"
                 v-model:booked-from="bookedFrom"
                 v-model:booked-to="bookedTo"
                 @change="onDateRangeChange"
                 :close-on-select="closeOnSelect"
                 :width="width"
  />

  <YearCalendar v-else-if="granularity === 'year'"
                :range="true"
                v-model:booked-from="bookedFrom"
                v-model:booked-to="bookedTo"
                @change="onDateRangeChange"
                :close-on-select="closeOnSelect"
                :width="width"
  />
</template>

<style scoped>

</style>