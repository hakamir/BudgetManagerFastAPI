<script setup lang="ts">
import {computed, onBeforeUnmount, ref, watch} from 'vue'
import {CircleStencil, Cropper} from 'vue-advanced-cropper'
import 'vue-advanced-cropper/dist/style.css'
import {ImagePlus, RotateCw, Trash2, ZoomIn, ZoomOut} from '@lucide/vue'
import BaseModal from '@components/modal/BaseModal.vue'
import {useUserStore} from '@stores/user.ts'
import UserAvatar from "@views/dashboard/settings/components/UserAvatar.vue";

const props = defineProps<{
  modelValue: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
}>()

// Must stay consistent with the backend (avatars.py)
const OUTPUT_SIZE = 512            // max side of the exported square, in px
const MIN_SIDE = 128               // backend rejects anything smaller
const MAX_SOURCE_BYTES = 10 * 1024 * 1024  // source file picked by the user
const ACCEPTED_TYPES = ['image/jpeg', 'image/png', 'image/webp', 'image/gif']

class CropError extends Error {
}

const userStore = useUserStore()
const user = computed(() => userStore.user)
const avatarUrl = computed(() => user.value?.profile.avatar_url ?? null)
const displayName = computed(() => {
  const p = user.value?.profile
  return [p?.firstname, p?.lastname].filter(Boolean).join(' ') || user.value?.email || ''
})

const step = ref<'select' | 'crop'>('select')
const src = ref<string | null>(null)
const cropper = ref<InstanceType<typeof Cropper> | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const isDragging = ref(false)
const isSaving = ref(false)
const isRemoving = ref(false)
const error = ref('')

const busy = computed(() => isSaving.value || isRemoving.value)

const close = () => emit('update:modelValue', false)

const revokeSrc = () => {
  if (src.value) URL.revokeObjectURL(src.value)
  src.value = null
}

const reset = () => {
  revokeSrc()
  step.value = 'select'
  error.value = ''
  isDragging.value = false
}

watch(() => props.modelValue, (open) => {
  if (!open) reset()
})
onBeforeUnmount(revokeSrc)

const pickFile = (file: File | undefined) => {
  error.value = ''
  if (!file) return
  if (!ACCEPTED_TYPES.includes(file.type)) {
    error.value = 'Unsupported format. Use a JPG, PNG, WebP or GIF image.'
    return
  }
  if (file.size > MAX_SOURCE_BYTES) {
    error.value = 'This image is too large (10 MB maximum).'
    return
  }
  revokeSrc()
  src.value = URL.createObjectURL(file)
  step.value = 'crop'
}

const onInputChange = (e: Event) => {
  const input = e.target as HTMLInputElement
  pickFile(input.files?.[0])
  input.value = ''  // allows picking the same file again
}

const onDrop = (e: DragEvent) => {
  isDragging.value = false
  pickFile(e.dataTransfer?.files?.[0])
}

const onCropperError = () => {
  reset()
  error.value = 'This image could not be read. Try another one.'
}

const zoomIn = () => cropper.value?.zoom(1.2)
const zoomOut = () => cropper.value?.zoom(1 / 1.2)
const rotate = () => cropper.value?.rotate(90)

// Exports the visible stencil area as an exact square (the backend rejects non-square images)
const buildSquareBlob = async (): Promise<Blob> => {
  const source = cropper.value?.getResult()?.canvas
  if (!source) throw new CropError('Nothing to crop.')

  const side = Math.min(source.width, source.height, OUTPUT_SIZE)
  if (side < MIN_SIDE) {
    throw new CropError('The selected area is too small. Zoom out or choose a larger image.')
  }

  const out = document.createElement('canvas')
  out.width = out.height = side
  const ctx = out.getContext('2d')
  if (!ctx) throw new CropError('Your browser cannot process this image.')
  ctx.imageSmoothingQuality = 'high'
  ctx.drawImage(source, 0, 0, side, side)

  // WebP when supported; browsers that cannot encode it fall back to PNG, which the backend accepts
  return new Promise((resolve, reject) =>
      out.toBlob(
          (blob) => blob ? resolve(blob) : reject(new CropError('Export failed.')),
          'image/webp',
          0.9,
      )
  )
}

const toMessage = (e: any): string => {
  if (e instanceof CropError) return e.message
  const status = e?.response?.status
  if (status === 413) return 'This image is too large.'
  if (status === 429) return 'Too many requests, please try again later.'
  if (status === 400) return e.response?.data?.detail ?? 'This image is not valid.'
  return 'Unable to update your avatar. Please try again.'
}

const onSave = async () => {
  if (busy.value) return
  error.value = ''
  isSaving.value = true
  try {
    const blob = await buildSquareBlob()
    await userStore.uploadAvatar(blob)
    close()
  } catch (e) {
    error.value = toMessage(e)
  } finally {
    isSaving.value = false
  }
}

const onRemove = async () => {
  if (busy.value) return
  error.value = ''
  isRemoving.value = true
  try {
    await userStore.deleteAvatar()
    close()
  } catch (e) {
    error.value = toMessage(e)
  } finally {
    isRemoving.value = false
  }
}
</script>

<template>
  <BaseModal
      :model-value="modelValue"
      @update:model-value="(v) => emit('update:modelValue', v)"
      title="Profile photo"
      max-width="max-w-md"
  >
    <input
        ref="fileInput"
        type="file"
        class="hidden"
        :accept="ACCEPTED_TYPES.join(',')"
        @change="onInputChange"
    />

    <!-- Step 1: choose a photo -->
    <div v-if="step === 'select'" class="flex flex-col items-center gap-5">
      <UserAvatar
          :src="avatarUrl"
          :name="displayName"
          class="size-28 text-3xl ring-1 ring-zinc-200 dark:ring-white/10"
      />

      <button
          type="button"
          @click="fileInput?.click()"
          @dragenter.prevent="isDragging = true"
          @dragover.prevent="isDragging = true"
          @dragleave.prevent="isDragging = false"
          @drop.prevent="onDrop"
          class="w-full flex flex-col items-center gap-2 rounded-xl border-2 border-dashed px-4 py-8 text-center
                 transition-colors duration-200"
          :class="isDragging
            ? 'border-royalblue-500 bg-royalblue-500/10'
            : 'border-zinc-300 dark:border-white/15 hover:border-royalblue-500 hover:bg-zinc-50 dark:hover:bg-white/5'"
      >
        <ImagePlus :size="22" class="text-zinc-400"/>
        <span class="text-sm font-medium text-zinc-800 dark:text-zinc-200">
          Drop a photo here or click to browse
        </span>
        <span class="text-xs text-zinc-500 dark:text-zinc-400">
          JPG, PNG, WebP or GIF. You choose the crop in the next step.
        </span>
      </button>
    </div>

    <!-- Step 2: position the photo -->
    <div v-else class="flex flex-col gap-4">
      <div class="overflow-hidden rounded-xl">
        <Cropper
            ref="cropper"
            class="h-80 w-full"
            :src="src ?? ''"
            :stencil-component="CircleStencil"
            :stencil-props="{ handlers: {}, movable: false, scalable: false }"
            :stencil-size="{ width: 240, height: 240 }"
            :canvas="{ maxWidth: OUTPUT_SIZE, maxHeight: OUTPUT_SIZE }"
            image-restriction="stencil"
            @error="onCropperError"
        />
      </div>

      <div class="flex flex-col items-center gap-2">
        <div class="flex items-center gap-1">
          <button type="button" @click="zoomOut" aria-label="Zoom out"
                  class="rounded-full p-2 text-zinc-500 hover:text-zinc-800 dark:hover:text-white hover:bg-zinc-100
                         dark:hover:bg-white/10 transition">
            <ZoomOut :size="18"/>
          </button>
          <button type="button" @click="zoomIn" aria-label="Zoom in"
                  class="rounded-full p-2 text-zinc-500 hover:text-zinc-800 dark:hover:text-white hover:bg-zinc-100
                         dark:hover:bg-white/10 transition">
            <ZoomIn :size="18"/>
          </button>
          <button type="button" @click="rotate" aria-label="Rotate 90 degrees"
                  class="rounded-full p-2 text-zinc-500 hover:text-zinc-800 dark:hover:text-white hover:bg-zinc-100
                         dark:hover:bg-white/10 transition">
            <RotateCw :size="18"/>
          </button>
        </div>
        <span class="text-xs text-zinc-500 dark:text-zinc-400">Drag to reposition, scroll or pinch to zoom.</span>
      </div>
    </div>

    <p v-if="error" role="alert" class="mt-4 text-sm font-medium text-rose-700 dark:text-rose-400">
      {{ error }}
    </p>

    <template #footer>
      <div class="flex items-center justify-between gap-3">
        <div>
          <button
              v-if="step === 'select' && avatarUrl"
              type="button"
              :disabled="busy"
              @click="onRemove"
              class="flex items-center gap-1.5 text-sm px-3 py-2 rounded-full text-rose-600 dark:text-rose-400
                     hover:bg-rose-50 dark:hover:bg-rose-500/10 disabled:opacity-40 transition"
          >
            <Trash2 :size="15"/>
            {{ isRemoving ? 'Removing...' : 'Remove photo' }}
          </button>
          <button
              v-else-if="step === 'crop'"
              type="button"
              :disabled="busy"
              @click="reset(); fileInput?.click()"
              class="text-sm px-3 py-2 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5
                     disabled:opacity-40 transition"
          >
            Choose another
          </button>
        </div>

        <div class="flex items-center gap-2">
          <button
              type="button"
              @click="close"
              class="text-sm px-4 py-2 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition"
          >
            Cancel
          </button>
          <button
              v-if="step === 'crop'"
              type="button"
              :disabled="busy"
              @click="onSave"
              class="text-sm font-medium px-4 py-2 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900
                     disabled:opacity-30 disabled:cursor-not-allowed hover:opacity-90 transition"
          >
            {{ isSaving ? 'Saving...' : 'Save photo' }}
          </button>
        </div>
      </div>
    </template>
  </BaseModal>
</template>