<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import {
  ElButton,
  ElDialog,
  ElDropdown,
  ElDropdownItem,
  ElDropdownMenu,
  ElInput,
  ElMessage,
  ElMessageBox,
  ElOption,
  ElSelect,
  ElSwitch,
  ElTooltip,
} from 'element-plus'
import {
  Braces,
  Ellipsis,
  Eye,
  EyeOff,
  Info,
  LockKeyhole,
  Plus,
  Search,
  Trash2,
  UploadCloud,
} from 'lucide-vue-next'
import type { ServiceEnvironment, ServiceEnvironmentVariable } from '@/entities/service'
import type { EnvRow, EnvRowInput } from '@/features/services/config/model/serviceConfigForm'
import { parseDotEnv } from '@/features/services/config/model/parseDotEnv'

const props = defineProps<{
  service: ServiceEnvironment
  environmentName: string
  editing: boolean
  saving: boolean
  form: { env: EnvRow[] }
}>()

const emit = defineEmits<{
  edit: []
  cancel: []
  save: []
  addEnv: []
  addEnvValues: [variables: EnvRowInput[]]
  removeEnv: [id: number]
  deleteEnv: [key: string]
}>()

const searchQuery = ref('')
const variableFilter = ref<'all' | 'sensitive' | 'plain'>('all')
const sortBy = ref<'updated' | 'name'>('updated')
const editingRowId = ref<number | null>(null)
const editingOriginalKey = ref('')
const createDialogVisible = ref(false)
const createRowIds = ref<number[]>([])
const fileInput = ref<HTMLInputElement | null>(null)
const revealedKeys = ref(new Set<string>())

const editingRow = computed(() => {
  if (editingRowId.value === null) return null
  return props.form.env.find((row) => row.id === editingRowId.value) ?? null
})

const createRows = computed(() => {
  const ids = new Set(createRowIds.value)
  return props.form.env.filter((row) => ids.has(row.id))
})

const visibleVariables = computed(() => {
  const query = searchQuery.value.trim().toLocaleLowerCase()
  return props.service.env
    .filter((variable) => {
      if (variableFilter.value === 'sensitive' && !variable.sensitive) return false
      if (variableFilter.value === 'plain' && variable.sensitive) return false
      if (!query) return true
      const searchableValue = variable.sensitive ? '' : variable.value
      return `${variable.key}\n${searchableValue}\n${variable.note ?? ''}`.toLocaleLowerCase().includes(query)
    })
    .sort((left, right) => {
      if (sortBy.value === 'name') {
        return right.key.localeCompare(left.key)
      }
      const leftIndex = props.service.env.findIndex((v) => v.key === left.key)
      const rightIndex = props.service.env.findIndex((v) => v.key === right.key)
      return rightIndex - leftIndex
    })
})

function resetEditor() {
  editingRowId.value = null
  editingOriginalKey.value = ''
}

function resetCreateDialog() {
  createRowIds.value = []
  createDialogVisible.value = false
  if (fileInput.value) fileInput.value.value = ''
}

async function openEditor(variable: ServiceEnvironmentVariable) {
  resetCreateDialog()
  editingOriginalKey.value = variable.key
  emit('edit')
  await nextTick()
  editingRowId.value = props.form.env.find((row) => row.key === variable.key)?.id ?? null
}

async function addCreateRow() {
  emit('addEnv')
  await nextTick()
  const rowId = props.form.env.at(-1)?.id
  if (rowId !== undefined) createRowIds.value.push(rowId)
}

async function openCreateDialog() {
  resetEditor()
  emit('edit')
  await nextTick()
  await addCreateRow()
  createDialogVisible.value = true
}

function removeCreateRow(id: number) {
  if (createRowIds.value.length <= 1) return
  createRowIds.value = createRowIds.value.filter((rowId) => rowId !== id)
  emit('removeEnv', id)
}

function cancelEditor() {
  resetEditor()
  emit('cancel')
}

function cancelCreateDialog() {
  resetCreateDialog()
  emit('cancel')
}

function handleCreateBeforeClose(done: () => void) {
  emit('cancel')
  createRowIds.value = []
  if (fileInput.value) fileInput.value.value = ''
  done()
}

function saveEditor() {
  if (!editingRow.value) return
  emit('save')
}

function saveCreatedVariables() {
  if (!createRows.value.length) return
  emit('save')
}

async function importDotEnv(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return

  try {
    const variables = parseDotEnv(await file.text())
    if (!variables.length) {
      ElMessage.warning('.env 文件中没有可导入的变量')
      return
    }

    for (const rowId of createRowIds.value) emit('removeEnv', rowId)
    emit('addEnvValues', variables.map((variable) => ({
      ...variable,
      sensitive: false,
      note: '',
    })))
    await nextTick()
    createRowIds.value = props.form.env.slice(-variables.length).map((row) => row.id)
    ElMessage.success(`已从 .env 导入 ${variables.length} 个变量`)
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '.env 文件解析失败')
  } finally {
    input.value = ''
  }
}

async function deleteVariable(key: string) {
  try {
    await ElMessageBox.confirm(
      `确定删除环境变量 ${key}？此操作保存后会影响下一次部署。`,
      '删除环境变量',
      {
        confirmButtonText: '删除',
        cancelButtonText: '取消',
        type: 'warning',
        confirmButtonClass: 'env-delete-confirm-button',
      },
    )
    emit('deleteEnv', key)
  } catch {
    // 用户取消删除时不需要反馈。
  }
}

function handleVariableCommand(command: string, variable: ServiceEnvironmentVariable) {
  if (command === 'edit') {
    void openEditor(variable)
    return
  }
  if (command === 'delete') void deleteVariable(variable.key)
}

function toggleReveal(key: string) {
  const next = new Set(revealedKeys.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  revealedKeys.value = next
}

function formattedUpdatedAt(value?: string | null) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '-'
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  }).format(date)
}

watch(() => props.editing, (editing) => {
  if (!editing) {
    resetEditor()
    resetCreateDialog()
  }
})
</script>

<template>
  <section class="env-manager">
    <header class="env-manager__heading">
      <div>
        <h3>环境变量</h3>
      </div>
      <ElButton class="env-add-button" :icon="Plus" :disabled="editing || saving" @click="openCreateDialog">
        新建环境变量
      </ElButton>
    </header>

    <div class="env-toolbar">
      <ElInput v-model="searchQuery" class="env-search" clearable placeholder="搜索变量">
        <template #prefix><Search :size="17" /></template>
      </ElInput>
      <ElSelect class="env-filter env-filter--environment" :model-value="environmentName" disabled>
        <ElOption :label="environmentName" :value="environmentName" />
      </ElSelect>
      <ElSelect v-model="variableFilter" class="env-filter">
        <ElOption label="全部变量" value="all" />
        <ElOption label="敏感变量" value="sensitive" />
        <ElOption label="普通变量" value="plain" />
      </ElSelect>
      <ElSelect v-model="sortBy" class="env-filter">
        <ElOption label="Last Updated" value="updated" />
        <ElOption label="Name" value="name" />
      </ElSelect>
    </div>

    <div v-if="visibleVariables.length" class="env-variable-list">
      <article
        v-for="variable in visibleVariables"
        :key="variable.key"
        class="env-variable-card"
        :class="{ 'is-editing': editingOriginalKey === variable.key && editingRow }"
      >
        <div class="env-variable-summary">
          <span class="env-variable-icon" :class="{ 'is-sensitive': variable.sensitive }">
            <LockKeyhole v-if="variable.sensitive" :size="18" />
            <Braces v-else :size="18" />
          </span>
          <div class="env-variable-name">
            <div class="env-variable-title">
              <strong>{{ variable.key }}</strong>
              <span v-if="variable.sensitive" class="env-sensitive-badge">Sensitive</span>
            </div>
            <span>{{ environmentName }}</span>
            <small v-if="variable.note">{{ variable.note }}</small>
          </div>
          <div v-if="!variable.sensitive" class="env-variable-value">
            <button
              type="button"
              class="env-reveal-button"
              :aria-label="revealedKeys.has(variable.key) ? '隐藏变量值' : '显示变量值'"
              @click="toggleReveal(variable.key)"
            >
              <EyeOff v-if="revealedKeys.has(variable.key)" :size="19" />
              <Eye v-else :size="19" />
            </button>
            <code>{{ revealedKeys.has(variable.key) ? variable.value || '—' : '••••••••••••' }}</code>
          </div>
          <span v-else class="env-variable-value-placeholder" />
          <span class="env-updated-at">更新于 {{ formattedUpdatedAt(variable.updated_at) }}</span>
          <ElDropdown trigger="click" placement="bottom-end" @command="handleVariableCommand($event, variable)">
            <button type="button" class="env-more-button" :aria-label="`${variable.key} 更多操作`">
              <Ellipsis :size="20" />
            </button>
            <template #dropdown>
              <ElDropdownMenu class="env-variable-menu">
                <ElDropdownItem command="edit">编辑</ElDropdownItem>
                <ElDropdownItem divided command="delete" class="env-variable-menu__delete">删除</ElDropdownItem>
              </ElDropdownMenu>
            </template>
          </ElDropdown>
        </div>

        <template v-if="editingOriginalKey === variable.key && editingRow">
          <div class="env-card-divider" />
          <div class="env-editor">
            <label><span>Key</span><ElInput v-model="editingRow.key" placeholder="APP_ENV" /></label>
            <label><span>Value</span><ElInput v-model="editingRow.value" type="textarea" :auto-size="{ minRows: 1, maxRows: 6 }" placeholder="production" /></label>
            <label><span>Note（可选）</span><ElInput v-model="editingRow.note" maxlength="500" show-word-limit placeholder="填写用途、轮换方式或联系人" /></label>
            <div class="env-editor__sensitive">
              <ElSwitch v-model="editingRow.sensitive" />
              <span>Sensitive</span>
              <ElTooltip content="敏感变量保存后不提供当前值查看" placement="top"><Info :size="15" /></ElTooltip>
            </div>
            <label>
              <span>Environment</span>
              <ElSelect :model-value="environmentName" disabled><ElOption :label="environmentName" :value="environmentName" /></ElSelect>
            </label>
          </div>
          <div class="env-editor__footer">
            <ElButton :disabled="saving" @click="cancelEditor">取消</ElButton>
            <ElButton class="env-save-button" :loading="saving" @click="saveEditor">保存</ElButton>
          </div>
        </template>
      </article>
    </div>

    <div v-else class="env-empty">
      <Braces :size="24" />
      <strong>{{ service.env.length ? '没有符合条件的变量' : '尚未配置环境变量' }}</strong>
      <span>{{ service.env.length ? '尝试调整搜索词或筛选条件。' : '添加变量后，它会在下一次部署时注入容器。' }}</span>
    </div>

    <ElDialog
      v-model="createDialogVisible"
      class="env-create-dialog"
      title="添加环境变量"
      width="min(680px, 92vw)"
      :close-on-click-modal="false"
      :before-close="handleCreateBeforeClose"
    >
      <div class="env-create-form">
        <section v-for="row in createRows" :key="row.id" class="env-create-entry">
          <button
            v-if="createRows.length > 1"
            type="button"
            class="env-create-entry__remove"
            aria-label="移除此变量"
            @click="removeCreateRow(row.id)"
          ><Trash2 :size="17" /></button>
          <label><span>Key</span><ElInput v-model="row.key" autofocus placeholder="APP_ENV" /></label>
          <label><span>Value</span><ElInput v-model="row.value" type="textarea" :auto-size="{ minRows: 1, maxRows: 6 }" placeholder="production" /></label>
          <label><span>Note（可选）</span><ElInput v-model="row.note" maxlength="500" placeholder="填写用途、轮换方式或联系人" /></label>
          <div class="env-editor__sensitive">
            <ElSwitch v-model="row.sensitive" />
            <span>Sensitive</span>
            <ElTooltip content="敏感变量保存后不提供当前值查看" placement="top"><Info :size="15" /></ElTooltip>
          </div>
        </section>

        <ElButton class="env-add-another" :icon="Plus" @click="addCreateRow">继续添加</ElButton>

        <label class="env-create-environment">
          <span>Environment</span>
          <ElSelect :model-value="environmentName" disabled><ElOption :label="environmentName" :value="environmentName" /></ElSelect>
        </label>
      </div>

      <template #footer>
        <div class="env-create-footer">
          <div class="env-import-area">
            <input ref="fileInput" type="file" hidden @change="importDotEnv">
            <ElButton :icon="UploadCloud" @click="fileInput?.click()">导入 .env</ElButton>
          </div>
          <div class="env-create-actions">
            <ElButton :disabled="saving" @click="cancelCreateDialog">取消</ElButton>
            <ElButton class="env-save-button" :loading="saving" @click="saveCreatedVariables">保存</ElButton>
          </div>
        </div>
      </template>
    </ElDialog>
  </section>
</template>

<style scoped>
.env-manager { display: flex; flex-direction: column; gap: 18px; }
.env-manager__heading { display: flex; align-items: flex-start; justify-content: space-between; gap: 20px; }
.env-manager__heading h3 { margin: 0; font-size: 17px; font-weight: 600; color: #18181b; }
.env-add-button { flex: 0 0 auto; color: #fff !important; background: #18181b !important; border-color: #18181b !important; }
.env-toolbar { display: grid; grid-template-columns: minmax(220px, 1fr) 160px 150px 140px; gap: 10px; }
.env-search, .env-filter { width: 100%; }
.env-toolbar :deep(.el-input__wrapper), .env-toolbar :deep(.el-select__wrapper) { min-height: 42px; }
.env-filter--environment :deep(.el-select__wrapper.is-disabled) { background: #f4f4f5; }
.env-variable-list { overflow: hidden; background: #fff; border: 1px solid #e4e4e7; border-radius: 11px; }
.env-variable-card { overflow: hidden; background: #fff; }
.env-variable-card + .env-variable-card { border-top: 1px solid #e4e4e7; }
.env-variable-card:hover, .env-variable-card.is-editing { background: #fafafa; }
.env-variable-summary { display: grid; grid-template-columns: 36px minmax(170px, .95fr) minmax(180px, 1.2fr) auto 32px; gap: 12px; min-height: 56px; align-items: center; padding: 10px 14px; }
.env-variable-icon { display: inline-flex; width: 32px; height: 32px; align-items: center; justify-content: center; color: #52525b; border: 1px solid #e4e4e7; border-radius: 50%; }
.env-variable-icon.is-sensitive { color: #71717a; }
.env-variable-name { display: flex; min-width: 0; flex-direction: column; gap: 3px; }
.env-variable-title { display: flex; min-width: 0; align-items: center; gap: 8px; }
.env-variable-name strong { overflow: hidden; font-family: "Geist Mono", ui-monospace, monospace; font-size: 14px; font-weight: 550; color: #18181b; text-overflow: ellipsis; white-space: nowrap; }
.env-variable-name > span, .env-variable-name small { overflow: hidden; font-size: 12px; color: #71717a; text-overflow: ellipsis; white-space: nowrap; }
.env-variable-name small { color: #52525b; }
.env-sensitive-badge { flex: 0 0 auto; padding: 3px 8px; font-size: 11px; font-weight: 600; color: #52525b; background: #e4e4e7; border-radius: 999px; }
.env-variable-value { display: flex; min-width: 0; align-items: center; gap: 10px; }
.env-variable-value code { overflow: hidden; font-family: "Geist Mono", ui-monospace, monospace; font-size: 13px; color: #3f3f46; letter-spacing: .05em; text-overflow: ellipsis; white-space: nowrap; }
.env-reveal-button, .env-more-button { display: inline-flex; align-items: center; justify-content: center; padding: 0; color: #71717a; cursor: pointer; background: transparent; border: 0; border-radius: 6px; }
.env-reveal-button { flex: 0 0 auto; width: 28px; height: 28px; }
.env-more-button { width: 34px; height: 34px; }
.env-reveal-button:hover, .env-more-button:hover { color: #18181b; background: #f4f4f5; }
.env-updated-at { font-size: 12px; color: #71717a; white-space: nowrap; }
.env-card-divider { height: 1px; margin: 0 18px; background: #e4e4e7; }
.env-editor { display: flex; flex-direction: column; gap: 18px; padding: 22px; background: #fff; }
.env-editor label, .env-create-form label, .env-create-entry { display: flex; flex-direction: column; gap: 8px; }
.env-editor label > span, .env-create-form label > span { font-size: 13px; font-weight: 500; color: #3f3f46; }
.env-editor :deep(.el-textarea__inner), .env-create-form :deep(.el-textarea__inner) { font-family: "Geist Mono", ui-monospace, monospace; line-height: 1.55; resize: vertical; }
.env-editor__sensitive { display: flex; align-items: center; gap: 9px; min-height: 34px; font-size: 14px; color: #52525b; }
.env-editor__sensitive svg { color: #a1a1aa; }
.env-editor__footer { display: flex; justify-content: flex-end; gap: 10px; padding: 16px 22px; background: #fafafa; border-top: 1px solid #eaeaea; }
.env-save-button { color: #fff !important; background: #18181b !important; border-color: #18181b !important; }
.env-empty { display: flex; min-height: 170px; align-items: center; justify-content: center; flex-direction: column; gap: 8px; color: #71717a; border: 1px dashed #d4d4d8; border-radius: 11px; }
.env-empty strong { font-size: 14px; color: #27272a; }
.env-empty span { font-size: 12px; }
.env-create-form { display: flex; flex-direction: column; gap: 22px; }
.env-create-entry { position: relative; gap: 16px; }
.env-create-entry + .env-create-entry { padding-top: 22px; border-top: 1px solid #eaeaea; }
.env-create-entry__remove { position: absolute; top: -2px; right: 0; display: inline-flex; padding: 6px; color: #71717a; cursor: pointer; background: transparent; border: 0; border-radius: 6px; }
.env-create-entry + .env-create-entry .env-create-entry__remove { top: 20px; }
.env-create-entry__remove:hover { color: #dc2626; background: #fef2f2; }
.env-add-another { align-self: flex-start; }
.env-create-environment { margin-top: 2px; }
.env-create-footer { display: flex; align-items: center; justify-content: space-between; gap: 16px; }
.env-import-area, .env-create-actions { display: flex; align-items: center; gap: 10px; }
:global(.env-create-dialog.el-dialog) { display: flex; flex-direction: column; max-height: calc(100vh - 48px); margin: 24px auto !important; overflow: hidden; border-radius: 13px; }
:global(.env-create-dialog .el-dialog__header) { flex: 0 0 auto; padding: 24px 26px 10px; }
:global(.env-create-dialog .el-dialog__title) { font-size: 24px; font-weight: 600; color: #18181b; letter-spacing: -.025em; }
:global(.env-create-dialog .el-dialog__body) { flex: 1 1 auto; min-height: 0; overflow-y: auto; padding: 20px 26px 26px; }
:global(.env-create-dialog .el-dialog__footer) { flex: 0 0 auto; padding: 16px 26px; background: #fafafa; border-top: 1px solid #eaeaea; }
:global(.env-variable-menu__delete) { color: #dc2626 !important; }
:global(.env-variable-menu__delete:hover) { color: #b91c1c !important; background: #fef2f2 !important; }
:global(.env-delete-confirm-button) { background: #dc2626 !important; border-color: #dc2626 !important; }
@media (max-width: 900px) {
  .env-toolbar { grid-template-columns: 1fr 1fr; }
  .env-variable-summary { grid-template-columns: 36px minmax(0, 1fr) 32px; }
  .env-variable-value, .env-variable-value-placeholder, .env-updated-at { grid-column: 2 / 3; }
  .env-more-button { grid-column: 3; grid-row: 1; }
}
@media (max-width: 640px) {
  .env-manager__heading { align-items: stretch; flex-direction: column; }
  .env-add-button { align-self: flex-start; }
  .env-toolbar { grid-template-columns: 1fr; }
  .env-variable-summary { grid-template-columns: 36px minmax(0, 1fr) 32px; gap: 12px; padding: 10px 14px; }
  .env-variable-value, .env-variable-value-placeholder, .env-updated-at { grid-column: 1 / -1; }
  .env-card-divider { margin: 0 14px; }
  .env-editor { padding: 18px 14px; }
  .env-create-footer { align-items: stretch; flex-direction: column; }
  .env-import-area { align-items: flex-start; flex-direction: column; }
  .env-create-actions { justify-content: flex-end; }
}
</style>
