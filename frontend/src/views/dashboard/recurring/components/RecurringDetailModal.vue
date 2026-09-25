<script setup lang="ts">
import {ref, watch} from 'vue'
import type {CategoryGroupsWithCategoriesByTransactionType} from '@api/category.ts'
import type {
  RecurringRevision,
  RecurringTransactionStructuralUpdate,
  RecurringRevisionCreate,
  RecurringRevisionCorrect
} from '@api/recurring.ts'
import type {RecurringTransactionView} from '@stores/recurring.ts'
import BaseModal from '@components/modal/BaseModal.vue'
import RecurringViewPanel from './RecurringViewPanel.vue'
import RecurringRuleForm from './RecurringRuleForm.vue'
import ConfirmInlineDelete from './ConfirmInlineDelete.vue'
import useRecurringStore from '@stores/recurring.ts'

type ViewMode = 'view' | 'edit-rule' | 'confirm-delete'

const props = defineProps<{
  modelValue: boolean
  recurring: RecurringTransactionView | undefined
  revisions: RecurringRevision[]
  categories: CategoryGroupsWithCategoriesByTransactionType
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  refresh: []
}>()

const store = useRecurringStore()

const mode = ref<ViewMode>('view')
const activeRevisionId = ref<string | null>(null)
const isCreatingRevision = ref(false)
const pendingDeleteRevisionId = ref<string | null>(null)
const isSaving = ref(false)

watch(() => props.recurring?.public_id, () => {
  mode.value = 'view'
  activeRevisionId.value = null
  isCreatingRevision.value = false
  pendingDeleteRevisionId.value = null
})

const close = () => {
  emit('update:modelValue', false)
  mode.value = 'view'
  activeRevisionId.value = null
  isCreatingRevision.value = false
  pendingDeleteRevisionId.value = null
}

// --- Rule editing ---
const saveRule = async (payload: RecurringTransactionStructuralUpdate) => {
  if (!props.recurring) return
  isSaving.value = true
  try {
    await store.updateRecurringStructural(props.recurring.public_id, payload)
    emit('refresh')
    mode.value = 'view'
  } finally {
    isSaving.value = false
  }
}

// --- Revision editing ---
const startCreateRevision = () => {
  isCreatingRevision.value = true;
  activeRevisionId.value = null
}
const startEditRevision = (revision: RecurringRevision) => {
  activeRevisionId.value = revision.public_id;
  isCreatingRevision.value = false
}
const cancelRevisionForm = () => {
  activeRevisionId.value = null;
  isCreatingRevision.value = false
}

const saveCreateRevision = async (payload: RecurringRevisionCreate) => {
  if (!props.recurring) return
  isSaving.value = true
  try {
    await store.createRevision(props.recurring.public_id, payload)
    isCreatingRevision.value = false
    emit('refresh')
  } finally {
    isSaving.value = false
  }
}

const saveCorrectRevision = async (revisionId: string, payload: RecurringRevisionCorrect) => {
  if (!props.recurring) return
  isSaving.value = true
  try {
    await store.correctRevision(props.recurring.public_id, revisionId, payload)
    activeRevisionId.value = null
    emit('refresh')
  } finally {
    isSaving.value = false
  }
}

const askDeleteRevision = (revision: RecurringRevision) => {
  pendingDeleteRevisionId.value = revision.public_id
}
const cancelDeleteRevision = () => {
  pendingDeleteRevisionId.value = null
}

const confirmDeleteRevision = async (revisionId: string) => {
  if (!props.recurring) return
  isSaving.value = true
  try {
    await store.deleteRevision(props.recurring.public_id, revisionId)
    pendingDeleteRevisionId.value = null
    emit('refresh')
  } finally {
    isSaving.value = false
  }
}

// --- Recurring deletion ---
const confirmDeleteRecurring = async () => {
  if (!props.recurring) return
  isSaving.value = true
  try {
    await store.deleteRecurring(props.recurring.public_id)
    close()
  } finally {
    isSaving.value = false
  }
}

const title = () => {
  if (mode.value === 'edit-rule') return 'Modify rule'
  if (mode.value === 'confirm-delete') return 'Delete recurring'
  return 'Recurring transaction details'
}
</script>

<template>
  <BaseModal :model-value="modelValue" @update:model-value="(v) => emit('update:modelValue', v)"
             :title="title()" max-width="max-w-xl">
    <template v-if="recurring">
      <RecurringViewPanel
          v-if="mode === 'view'"
          :recurring="recurring"
          :revisions="revisions"
          :active-revision-id="activeRevisionId"
          :is-creating-revision="isCreatingRevision"
          :pending-delete-id="pendingDeleteRevisionId"
          :is-saving="isSaving"
          @start-edit-rule="mode = 'edit-rule'"
          @start-create-revision="startCreateRevision"
          @start-edit-revision="startEditRevision"
          @cancel-revision-form="cancelRevisionForm"
          @save-create-revision="saveCreateRevision"
          @save-correct-revision="saveCorrectRevision"
          @ask-delete-revision="askDeleteRevision"
          @cancel-delete-revision="cancelDeleteRevision"
          @confirm-delete-revision="confirmDeleteRevision"
          @ask-delete-recurring="mode = 'confirm-delete'"
      />

      <RecurringRuleForm
          v-else-if="mode === 'edit-rule'"
          :recurring="recurring"
          :categories="categories"
          :is-saving="isSaving"
          @cancel="mode = 'view'"
          @save="saveRule"
      />

      <ConfirmInlineDelete
          v-else
          :message="`« ${recurring.label} » and its future occurrences will be deleted permanently.`"
          :is-deleting="isSaving"
          @cancel="mode = 'view'"
          @confirm="confirmDeleteRecurring"
      />
    </template>

    <template #footer>
      <div v-if="mode === 'view'" class="flex justify-end">
        <button type="button" @click="close"
                class="text-sm px-4 py-2 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition">
          Close
        </button>
      </div>
    </template>
  </BaseModal>
</template>