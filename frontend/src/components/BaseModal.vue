<script setup lang="ts">
import {watch, onBeforeUnmount} from 'vue'
import { X } from '@lucide/vue'

const props = defineProps<{
  modelValue: boolean
  title?: string
  maxWidth?: string // tailwind class, e.g. 'max-w-lg' (default) or 'max-w-2xl'
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
}>()

function close() {
  emit('update:modelValue', false)
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape' && props.modelValue) close()
}

watch(
    () => props.modelValue,
    (open) => {
      if (open) {
        document.addEventListener('keydown', onKeydown)
        document.body.style.overflow = 'hidden'
      } else {
        document.removeEventListener('keydown', onKeydown)
        document.body.style.overflow = ''
      }
    },
)

onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKeydown)
  document.body.style.overflow = ''
})
</script>

<template>
  <Teleport to="body">
    <Transition
        enter-active-class="transition duration-200 ease-out"
        enter-from-class="opacity-0"
        enter-to-class="opacity-100"
        leave-active-class="transition duration-150 ease-in"
        leave-from-class="opacity-100"
        leave-to-class="opacity-0"
    >
      <div v-if="modelValue" class="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6">
        <!-- Backdrop -->
        <div
            class="absolute inset-0 bg-zinc-900/40 dark:bg-black/60 backdrop-blur-sm"
            @click="close"
        />

        <!-- Panel -->
        <Transition
            enter-active-class="transition duration-200 ease-out"
            enter-from-class="opacity-0 scale-95 translate-y-2"
            enter-to-class="opacity-100 scale-100 translate-y-0"
            leave-active-class="transition duration-150 ease-in"
            leave-from-class="opacity-100 scale-100 translate-y-0"
            leave-to-class="opacity-0 scale-95 translate-y-2"
        >
          <div
              v-if="modelValue"
              class="relative w-full flex flex-col max-h-[90vh]
                   rounded-2xl border border-zinc-200 dark:border-white/10
                   bg-white/90 dark:bg-zinc-900/90 backdrop-blur-xl shadow-2xl"
              :class="maxWidth ?? 'max-w-lg'"
              @click.stop
          >
            <div
                v-if="title || $slots.header"
                class="flex items-center justify-between px-6 pt-5 pb-4 border-b border-zinc-100 dark:border-white/5 shrink-0"
            >
              <slot name="header">
                <h2 class="font-display text-lg font-semibold text-zinc-900 dark:text-white">
                  {{ title }}
                </h2>
              </slot>
              <button
                  type="button"
                  @click="close"
                  class="rounded-full p-1.5 text-zinc-400 hover:text-zinc-700 dark:hover:text-white
                       hover:bg-zinc-100 dark:hover:bg-white/10 transition"
              >
                <X :size="18"/>
              </button>
            </div>

            <div class="overflow-y-auto px-6 py-5 flex-1">
              <slot/>
            </div>

            <div v-if="$slots.footer" class="px-6 py-4 border-t border-zinc-100 dark:border-white/5 shrink-0">
              <slot name="footer"/>
            </div>
          </div>
        </Transition>
      </div>
    </Transition>
  </Teleport>
</template>