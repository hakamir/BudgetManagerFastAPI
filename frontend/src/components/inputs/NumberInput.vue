<script setup lang="ts">
import { ref, watch, computed } from 'vue'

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
})

const emit = defineEmits<{
  'update:modelValue': [value: number | null]
}>()

const displayValue = ref(formatForDisplay(props.modelValue))

const currencyMeta = computed(() => {
  try {
    const parts = new Intl.NumberFormat(navigator.language, {
      style: 'currency',
      currency: props.currency,
      currencyDisplay: 'symbol',
    }).formatToParts(1)

    const symbol = parts.find((p) => p.type === 'currency')?.value ?? props.currency
    const symbolIndex = parts.findIndex((p) => p.type === 'currency')
    const firstValueIndex = parts.findIndex((p) => p.type === 'integer')
    const position: 'prefix' | 'suffix' = symbolIndex < firstValueIndex ? 'prefix' : 'suffix'

    return { symbol, position }
  } catch {
    return { symbol: props.currency, position: 'suffix' as const }
  }
})

function formatForDisplay(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return ''
  return value.toString().replace('.', ',')
}

function toNumber(value: string): number | null {
  if (value === '' || value === '-' || value === ',' || value === '.') return null
  const num = parseFloat(value.replace(',', '.'))
  return Number.isNaN(num) ? null : num
}

function sanitize(raw: string): string {
  let value = raw.replace(props.allowNegative ? /[^0-9.,-]/g : /[^0-9.,]/g, '')

  if (props.allowNegative) {
    const negative = value.startsWith('-')
    value = value.replace(/-/g, '')
    if (negative) value = '-' + value
  }

  const sepIndex = value.search(/[.,]/)
  if (sepIndex !== -1) {
    const integerPart = value.slice(0, sepIndex + 1)
    const decimalPart = value.slice(sepIndex + 1).replace(/[.,]/g, '').slice(0, 2)
    value = integerPart + decimalPart
  }

  return value
}

function onInput(event: Event) {
  const target = event.target as HTMLInputElement
  const sanitized = sanitize(target.value)
  displayValue.value = sanitized
  target.value = sanitized
  emit('update:modelValue', toNumber(sanitized))
}

const TYPING_REGEX = /^-?\d*[.,]?\d{0,2}$/

function onKeydown(event: KeyboardEvent) {
  const controlKeys = [
    'Backspace', 'Delete', 'Tab', 'Escape', 'Enter',
    'ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End',
  ]
  if (controlKeys.includes(event.key) || event.metaKey || event.ctrlKey) return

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

  if (!TYPING_REGEX.test(nextValue)) event.preventDefault()
}

function onPaste(event: ClipboardEvent) {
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

function onBlur() {
  let num = toNumber(displayValue.value)
  if (num !== null) {
    if (props.min !== undefined) num = Math.max(props.min, num)
    if (props.max !== undefined) num = Math.min(props.max, num)
  }
  displayValue.value = formatForDisplay(num)
  emit('update:modelValue', num)
}

watch(
  () => props.modelValue,
  (value) => {
    if (toNumber(displayValue.value) !== value) {
      displayValue.value = formatForDisplay(value)
    }
  }
)
</script>

<template>
  <div class="relative inline-flex items-center" :style="{ width }">
    <span
      v-if="currencyMeta.position === 'prefix'"
      class="absolute left-2.5 text-sm font-mono text-zinc-400 select-none pointer-events-none"
    >
      {{ currencyMeta.symbol }}
    </span>

    <input
      type="text"
      inputmode="decimal"
      :value="displayValue"
      :placeholder="placeholder"
      :disabled="disabled"
      @input="onInput"
      @keydown="onKeydown"
      @paste="onPaste"
      @blur="onBlur"
      class="w-full rounded-lg border border-zinc-200 dark:border-white/10 bg-white dark:bg-white/5
           py-1.5 text-sm font-mono tabular-nums text-right text-zinc-900 dark:text-white
           placeholder:text-zinc-400 disabled:opacity-50 disabled:cursor-not-allowed"
      :class="[currencyMeta.position === 'prefix' ? 'pl-6 pr-2.5' : 'pl-2.5 pr-7',
      error ? 'bg-red-800/10! text-red-700!' : '']"
    />

    <span
      v-if="currencyMeta.position === 'suffix'"
      class="absolute right-2.5 text-sm font-mono text-zinc-400 select-none pointer-events-none"
    >
      {{ currencyMeta.symbol }}
    </span>
  </div>
</template>