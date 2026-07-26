<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import {
  ElButton,
  ElDialog,
  ElDropdown,
  ElDropdownItem,
  ElDropdownMenu,
  ElInput,
  ElMessageBox,
} from 'element-plus'
import { ArrowRight, Cable, Ellipsis, Plus } from 'lucide-vue-next'
import type { ServiceEnvironment, ServicePortMapping } from '@/entities/service'
import type { PortRow } from '@/features/services/config/model/serviceConfigForm'

const props = defineProps<{
  service: ServiceEnvironment
  environmentName: string
  editing: boolean
  saving: boolean
  form: { ports: PortRow[] }
}>()

const emit = defineEmits<{
  edit: []
  cancel: []
  save: []
  addPort: []
  deletePort: [id: string]
}>()

const editingMappingId = ref<string | null>(null)
const editingRowId = ref<number | null>(null)
const createDialogVisible = ref(false)
const createRowId = ref<number | null>(null)

const editingRow = computed(() => {
  if (editingRowId.value === null) return null
  return props.form.ports.find((row) => row.id === editingRowId.value) ?? null
})

const createRow = computed(() => {
  if (createRowId.value === null) return null
  return props.form.ports.find((row) => row.id === createRowId.value) ?? null
})

function resetEditor() {
  editingMappingId.value = null
  editingRowId.value = null
}

function resetCreateDialog() {
  createDialogVisible.value = false
  createRowId.value = null
}

async function openEditor(mapping: ServicePortMapping) {
  resetCreateDialog()
  editingMappingId.value = mapping.id ?? null
  emit('edit')
  await nextTick()
  editingRowId.value = props.form.ports.find((row) => row.mappingId === mapping.id)?.id ?? null
}

async function openCreateDialog() {
  resetEditor()
  emit('edit')
  await nextTick()
  emit('addPort')
  await nextTick()
  createRowId.value = props.form.ports.at(-1)?.id ?? null
  createDialogVisible.value = true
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
  createRowId.value = null
  done()
}

async function deleteMapping(mapping: ServicePortMapping) {
  if (!mapping.id) return
  try {
    await ElMessageBox.confirm(
      `确定删除端口映射 ${mapping.host_port}:${mapping.container_port}？`,
      '删除端口映射',
      {
        confirmButtonText: '删除',
        cancelButtonText: '取消',
        type: 'warning',
        confirmButtonClass: 'port-delete-confirm-button',
      },
    )
    emit('deletePort', mapping.id)
  } catch {
    // 用户取消删除时不需要反馈。
  }
}

function handleMappingCommand(command: string, mapping: ServicePortMapping) {
  if (command === 'edit') {
    void openEditor(mapping)
    return
  }
  if (command === 'delete') void deleteMapping(mapping)
}

function formattedUpdatedAt(value?: string | null) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '-'
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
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
  <section class="port-manager">
    <header class="port-manager__heading">
      <h3>端口映射</h3>
      <ElButton
        class="port-add-button"
        :icon="Plus"
        :disabled="editing || saving"
        @click="openCreateDialog"
      >
        新建端口映射
      </ElButton>
    </header>

    <div v-if="service.ports.length" class="port-mapping-list">
      <article
        v-for="mapping in service.ports"
        :key="mapping.id || `${mapping.host_port}:${mapping.container_port}`"
        class="port-mapping-card"
        :class="{ 'is-editing': editingMappingId === mapping.id && editingRow }"
      >
        <div class="port-mapping-summary">
          <span class="port-mapping-icon"><Cable :size="18" /></span>
          <div class="port-mapping-details">
            <div class="port-endpoint">
              <div><small>主机端口</small><code>{{ mapping.host_port }}</code></div>
              <ArrowRight :size="17" />
              <div><small>容器端口</small><code>{{ mapping.container_port }}</code></div>
            </div>
            <span class="port-environment">{{ environmentName }}</span>
          </div>
          <span class="port-updated-at">更新于 {{ formattedUpdatedAt(mapping.updated_at) }}</span>
          <ElDropdown trigger="click" placement="bottom-end" @command="handleMappingCommand($event, mapping)">
            <button type="button" class="port-more-button" :aria-label="`${mapping.host_port}:${mapping.container_port} 更多操作`">
              <Ellipsis :size="20" />
            </button>
            <template #dropdown>
              <ElDropdownMenu>
                <ElDropdownItem command="edit">编辑</ElDropdownItem>
                <ElDropdownItem divided command="delete" class="port-mapping-menu__delete">删除</ElDropdownItem>
              </ElDropdownMenu>
            </template>
          </ElDropdown>
        </div>

        <template v-if="editingMappingId === mapping.id && editingRow">
          <div class="port-card-divider" />
          <div class="port-editor">
            <label><span>主机端口</span><ElInput v-model="editingRow.host" type="number" min="1" max="65535" placeholder="8080" /></label>
            <ArrowRight :size="18" />
            <label><span>容器端口</span><ElInput v-model="editingRow.container" type="number" min="1" max="65535" placeholder="80" /></label>
          </div>
          <div class="port-editor__footer">
            <ElButton :disabled="saving" @click="cancelEditor">取消</ElButton>
            <ElButton class="port-save-button" :loading="saving" @click="emit('save')">保存</ElButton>
          </div>
        </template>
      </article>
    </div>

    <div v-else class="port-empty">
      <Cable :size="24" />
      <strong>尚未配置端口映射</strong>
      <span>添加映射后，服务可通过主机端口从容器外部访问。</span>
    </div>

    <ElDialog
      v-model="createDialogVisible"
      class="port-create-dialog"
      title="添加端口映射"
      width="min(560px, 92vw)"
      :close-on-click-modal="false"
      :before-close="handleCreateBeforeClose"
    >
      <div v-if="createRow" class="port-create-form">
        <label><span>主机端口</span><ElInput v-model="createRow.host" type="number" min="1" max="65535" autofocus placeholder="8080" /></label>
        <ArrowRight :size="18" />
        <label><span>容器端口</span><ElInput v-model="createRow.container" type="number" min="1" max="65535" placeholder="80" /></label>
      </div>
      <p class="port-create-hint">端口映射会在服务下一次部署后生效。</p>

      <template #footer>
        <div class="port-create-footer">
          <ElButton :disabled="saving" @click="cancelCreateDialog">取消</ElButton>
          <ElButton class="port-save-button" :loading="saving" @click="emit('save')">保存</ElButton>
        </div>
      </template>
    </ElDialog>
  </section>
</template>

<style scoped>
.port-manager { display: flex; flex-direction: column; gap: 18px; }
.port-manager__heading { display: flex; align-items: flex-start; justify-content: space-between; gap: 20px; }
.port-manager__heading h3 { margin: 0; font-size: 17px; font-weight: 600; color: #18181b; }
.port-add-button { flex: 0 0 auto; color: #fff !important; background: #18181b !important; border-color: #18181b !important; }
.port-mapping-list { overflow: hidden; background: #fff; border: 1px solid #e4e4e7; border-radius: 11px; }
.port-mapping-card { overflow: hidden; background: #fff; }
.port-mapping-card + .port-mapping-card { border-top: 1px solid #e4e4e7; }
.port-mapping-card:hover, .port-mapping-card.is-editing { background: #fafafa; }
.port-mapping-summary { display: grid; grid-template-columns: 36px minmax(220px, 1fr) auto 32px; gap: 12px; min-height: 56px; align-items: center; padding: 10px 14px; }
.port-mapping-icon { display: inline-flex; width: 32px; height: 32px; align-items: center; justify-content: center; color: #52525b; border: 1px solid #e4e4e7; border-radius: 50%; }
.port-mapping-details { display: flex; min-width: 0; flex-direction: column; gap: 4px; }
.port-endpoint { display: flex; min-width: 0; align-items: center; gap: 12px; color: #a1a1aa; }
.port-endpoint div { display: flex; min-width: 0; flex-direction: column; gap: 2px; }
.port-endpoint small { font-size: 11px; color: #a1a1aa; }
.port-endpoint code { font-family: "Geist Mono", ui-monospace, monospace; font-size: 13px; color: #3f3f46; }
.port-environment { font-size: 12px; color: #71717a; }
.port-updated-at { font-size: 12px; color: #71717a; white-space: nowrap; }
.port-more-button { display: inline-flex; width: 34px; height: 34px; align-items: center; justify-content: center; padding: 0; color: #71717a; cursor: pointer; background: transparent; border: 0; border-radius: 6px; }
.port-more-button:hover { color: #18181b; background: #f4f4f5; }
.port-card-divider { height: 1px; margin: 0 18px; background: #e4e4e7; }
.port-editor, .port-create-form { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); gap: 14px; align-items: end; }
.port-editor { padding: 22px; background: #fff; }
.port-editor > svg, .port-create-form > svg { margin-bottom: 9px; color: #a1a1aa; }
.port-editor label, .port-create-form label { display: flex; flex-direction: column; gap: 8px; }
.port-editor label > span, .port-create-form label > span { font-size: 13px; font-weight: 500; color: #3f3f46; }
.port-editor :deep(.el-input__inner), .port-create-form :deep(.el-input__inner) { font-family: "Geist Mono", ui-monospace, monospace; }
.port-editor__footer { display: flex; justify-content: flex-end; gap: 10px; padding: 16px 22px; background: #fafafa; border-top: 1px solid #eaeaea; }
.port-save-button { color: #fff !important; background: #18181b !important; border-color: #18181b !important; }
.port-empty { display: flex; min-height: 150px; align-items: center; justify-content: center; flex-direction: column; gap: 8px; color: #71717a; border: 1px dashed #d4d4d8; border-radius: 11px; }
.port-empty strong { font-size: 14px; color: #27272a; }
.port-empty span { font-size: 12px; }
.port-create-hint { margin: 18px 0 0; font-size: 12px; color: #71717a; }
.port-create-footer { display: flex; justify-content: flex-end; gap: 10px; }
:global(.port-create-dialog.el-dialog) { border-radius: 13px; }
:global(.port-create-dialog .el-dialog__header) { padding: 24px 26px 10px; }
:global(.port-create-dialog .el-dialog__title) { font-size: 24px; font-weight: 600; color: #18181b; letter-spacing: -.025em; }
:global(.port-create-dialog .el-dialog__body) { padding: 20px 26px 26px; }
:global(.port-create-dialog .el-dialog__footer) { padding: 16px 26px; background: #fafafa; border-top: 1px solid #eaeaea; }
:global(.port-mapping-menu__delete) { color: #dc2626 !important; }
:global(.port-mapping-menu__delete:hover) { color: #b91c1c !important; background: #fef2f2 !important; }
:global(.port-delete-confirm-button) { background: #dc2626 !important; border-color: #dc2626 !important; }
@media (max-width: 900px) {
  .port-mapping-summary { grid-template-columns: 36px minmax(0, 1fr) 32px; }
  .port-updated-at { grid-column: 2 / 3; }
  .port-more-button { grid-column: 3; grid-row: 1; }
}
@media (max-width: 640px) {
  .port-manager__heading { align-items: stretch; flex-direction: column; }
  .port-add-button { align-self: flex-start; }
  .port-mapping-summary { grid-template-columns: 36px minmax(0, 1fr) 32px; }
  .port-updated-at { grid-column: 1 / -1; }
  .port-editor, .port-create-form { grid-template-columns: 1fr; align-items: stretch; }
  .port-editor > svg, .port-create-form > svg { justify-self: center; margin: 0; transform: rotate(90deg); }
}
</style>
