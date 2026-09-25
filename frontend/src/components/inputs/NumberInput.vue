<script setup lang="ts">
import InputBase from './InputBase.vue'

interface Props {
  modelValue: number
  min?: number
  max?: number
  step?: number
  disabled?: boolean
  error?: boolean
  width?: string
}

const props = withDefaults(defineProps<Props>(), {
  min: 1,
  max: Infinity,
  step: 1,
  disabled: false,
  error: false,
  width: undefined,
})

const emit = defineEmits<{
  'update:modelValue': [value: number]
}>()

const decrement = () => {
  if (props.disabled) return

  emit('update:modelValue',
      Math.max(props.min, props.modelValue - props.step)
  )
}

const increment = () => {
  if (props.disabled) return

  emit('update:modelValue',
      Math.min(props.max, props.modelValue + props.step)
  )
}

const onInput = (event: Event) => {
  const value = Number((event.target as HTMLInputElement).value)

  if (Number.isNaN(value)) return

  emit('update:modelValue',
      Math.min(props.max, Math.max(props.min, value))
  )
}
</script>

<template>
  <InputBase :disabled="disabled" :error="error" :width="width">
    <button type="button"
            :disabled="disabled || modelValue <= min"
            class="flex size-8 shrink-0 items-center justify-center text-zinc-500 dark:text-zinc-400
            hover:bg-zinc-100 dark:hover:bg-white/10 hover:text-zinc-900 dark:hover:text-white
            disabled:pointer-events-none  disabled:opacity-30 transition-colors"
            @click="decrement"
    >
      −
    </button>

    <input :value="modelValue"
           type="number"
           :min="min"
           :max="max"
           :step="step"
           :disabled="disabled"
           class="w-10 border-0 bg-transparent p-0 text-center text-sm font-medium text-zinc-900 dark:text-white
           outline-none focus:ring-0 disabled:cursor-not-allowed [appearance:textfield]
           [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none"
           @input="onInput"
    />

    <button type="button"
            :disabled="disabled || modelValue >= max"
            class="flex size-8 shrink-0 items-center justify-center text-zinc-500 dark:text-zinc-400
             hover:bg-zinc-100 dark:hover:bg-white/10 hover:text-zinc-900 dark:hover:text-white
             disabled:pointer-events-none disabled:opacity-30 transition-colors"
            @click="increment"
    >
      +
    </button>
  </InputBase>
</template>