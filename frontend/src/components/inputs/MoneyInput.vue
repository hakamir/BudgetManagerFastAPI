<script setup lang="ts">
import {computed, ref, watch} from 'vue'
import {useI18n} from 'vue-i18n'
import InputBase from './InputBase.vue'

const {locale} = useI18n()

const props = withDefaults(defineProps<{
  modelValue?: number | null
  currency?: string
  placeholder?: string
  min?: number
  max?: number
  allowNegative?: boolean
  disabled?: boolean
  width?: string
  error?: boolean
}>(), {
  modelValue: null,
  currency: 'USD',
  placeholder: '0,00',
  min: undefined,
  max: undefined,
  allowNegative: false,
  disabled: false,
  width: '6rem',
  error: false,
})

const emit = defineEmits<{
  'update:modelValue': [value: number | null]
}>()

const currencyMeta = computed(() => {
  try {
    const parts = new Intl.NumberFormat(locale.value, {
      style: 'currency',
      currency: props.currency,
      currencyDisplay: 'symbol',
    }).formatToParts(1)

    const symbol = parts.find((part) => part.type === 'currency')?.value ?? props.currency
    const symbolIndex = parts.findIndex((part) => part.type === 'currency')
    const firstValueIndex = parts.findIndex((part) => part.type === 'integer')

    const position: 'prefix' | 'suffix' =
      symbolIndex < firstValueIndex ? 'prefix' : 'suffix'

    return { symbol, position }
  } catch {
    return {
      symbol: props.currency,
      position: 'suffix' as const,
    }
  }
})

const formatForDisplay = (value: number | null | undefined): string => {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return ''
  }

  return value.toString().replace('.', ',')
}

const displayValue = ref(formatForDisplay(props.modelValue))


const toNumber = (value: string): number | null => {
  if (value === '' || value === '-' || value === ',' || value === '.') {
    return null
  }

  const num = parseFloat(value.replace(',', '.'))

  return Number.isNaN(num) ? null : num
}

const sanitize = (raw: string): string => {
  let value = raw.replace(
      props.allowNegative ? /[^0-9.,-]/g : /[^0-9.,]/g,
      ''
  )

  if (props.allowNegative) {
    const negative = value.startsWith('-')

    value = value.replace(/-/g, '')

    if (negative) {
      value = '-' + value
    }
  }

  const separatorIndex = value.search(/[.,]/)

  if (separatorIndex !== -1) {
    const integerPart = value.slice(0, separatorIndex + 1)
    const decimalPart = value
        .slice(separatorIndex + 1)
        .replace(/[.,]/g, '')
        .slice(0, 2)

    value = integerPart + decimalPart
  }

  return value
}

const onInput = (event: Event) => {
  const target = event.target as HTMLInputElement
  const sanitized = sanitize(target.value)

  displayValue.value = sanitized
  target.value = sanitized

  emit('update:modelValue', toNumber(sanitized))
}

const TYPING_REGEX = /^-?\d*[.,]?\d{0,2}$/

const onKeydown = (event: KeyboardEvent) => {
  const controlKeys = [
    'Backspace',
    'Delete',
    'Tab',
    'Escape',
    'Enter',
    'ArrowLeft',
    'ArrowRight',
    'ArrowUp',
    'ArrowDown',
    'Home',
    'End',
  ]

  if ( controlKeys.includes(event.key) || event.metaKey || event.ctrlKey ) return

  const allowedChars = props.allowNegative ? /^[0-9.,-]$/ : /^[0-9.,]$/

  if (!allowedChars.test(event.key)) {
    event.preventDefault()
    return
  }

  const target = event.target as HTMLInputElement

  const nextValue =
      target.value.slice(0, target.selectionStart ?? 0) +
      event.key +
      target.value.slice(target.selectionEnd ?? 0)

  if (!TYPING_REGEX.test(nextValue)) {
    event.preventDefault()
  }
}

const onPaste = (event: ClipboardEvent) => {
  event.preventDefault()

  const pasted = event.clipboardData?.getData('text') ?? ''
  const target = event.target as HTMLInputElement

  const nextValue =
      target.value.slice(0, target.selectionStart ?? 0) +
      pasted +
      target.value.slice(target.selectionEnd ?? 0)

  const sanitized = sanitize(nextValue)
  displayValue.value = sanitized

  emit('update:modelValue', toNumber(sanitized))
}

const onBlur = () => {
  let num = toNumber(displayValue.value)

  if (num !== null) {
    if (props.min !== undefined) {
      num = Math.max(props.min, num)
    }

    if (props.max !== undefined) {
      num = Math.min(props.max, num)
    }
  }

  displayValue.value = formatForDisplay(num)
  emit('update:modelValue', num)
}

watch(() => props.modelValue, (value) => {
      if (toNumber(displayValue.value) !== value) {
        displayValue.value = formatForDisplay(value)
      }
    }
)
</script>

<template>
  <InputBase :disabled="disabled" :error="error" :width="width">
    <span v-if="currencyMeta.position === 'prefix'"
          class="pl-2.5 text-sm font-mono text-zinc-400 select-none pointer-events-none"
    >
      {{ currencyMeta.symbol }}
    </span>

    <input type="text"
           inputmode="decimal"
           :value="displayValue"
           :placeholder="placeholder"
           :disabled="disabled"
           class="w-full min-w-0 border-0 bg-transparent py-1.5 text-sm font-mono tabular-nums text-right
           text-zinc-900 dark:text-white placeholder:text-zinc-400 outline-none focus:ring-0
             disabled:cursor-not-allowed"
           @input="onInput"
           @keydown="onKeydown"
           @paste="onPaste"
           @blur="onBlur"
    />

    <span v-if="currencyMeta.position === 'suffix'"
          class="pl-1 pr-2.5 text-sm font-mono text-zinc-400 select-none pointer-events-none"
    >
      {{ currencyMeta.symbol }}
    </span>
  </InputBase>
</template>