<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  ElEmpty,
  ElScrollbar,
} from 'element-plus'
import CommonCommandCard from './CommonCommandCard.vue'
import { UiFormField, UiInput, UiModal, UiSheet } from '@/shared/ui'
import { notify } from '@/shared/lib/uiFeedback'
import type {
  CommonCommandPreset,
  CommonCommandPresetInput,
} from '@/features/agents/commands/model/useCommonCommands'

const props = defineProps<{
  commands: CommonCommandPreset[]
}>()

const emit = defineEmits<{
  (e: 'save-preset', payload: CommonCommandPresetInput): void
  (e: 'remove-preset', id: string): void
  (e: 'apply-preset', item: CommonCommandPreset): void
}>()

const dialogVisible = ref(false)
const editingPresetId = ref<string | null>(null)
const form = ref({
  title: '',
  command: '',
  remark: '',
})
const initialForm = ref('')
const formDirty = computed(() => JSON.stringify(form.value) !== initialForm.value)

const dialogTitle = computed(() =>
  editingPresetId.value ? '编辑常用指令' : '新增常用指令',
)

function openCreateDialog() {
  editingPresetId.value = null
  form.value = {
    title: '',
    command: '',
    remark: '',
  }
  initialForm.value = JSON.stringify(form.value)
  dialogVisible.value = true
}

function openEditDialog(item: CommonCommandPreset) {
  editingPresetId.value = item.id
  form.value = {
    title: item.title,
    command: item.command,
    remark: item.remark ?? '',
  }
  initialForm.value = JSON.stringify(form.value)
  dialogVisible.value = true
}

function savePreset() {
  const title = form.value.title.trim()
  const command = form.value.command.trim()

  if (!title) {
    notify.warning('请输入指令标题')
    return
  }

  if (!command) {
    notify.warning('请输入指令内容')
    return
  }

  emit('save-preset', {
    id: editingPresetId.value,
    title,
    command,
    remark: form.value.remark,
  })

  dialogVisible.value = false
}

defineExpose({
  openCreate: openCreateDialog,
})
</script>

<template>
  <div class="preset-panel">
    <div v-if="commands.length === 0" class="preset-empty">
      <el-empty description="还没有常用指令" :image-size="54" />
    </div>

    <el-scrollbar v-else class="preset-scroll">
      <div class="preset-list">
        <CommonCommandCard
          v-for="item in commands"
          :key="item.id"
          :item="item"
          @apply="emit('apply-preset', $event)"
          @edit="openEditDialog"
          @remove="emit('remove-preset', $event)"
        />
      </div>
    </el-scrollbar>

    <component
      :is="editingPresetId ? UiSheet : UiModal"
      v-model:open="dialogVisible"
      :title="dialogTitle"
      :dirty="formDirty"
      confirm-text="保存"
      @confirm="savePreset"
    >
      <div class="command-form">
        <UiFormField label="标题" required>
          <UiInput v-model="form.title" maxlength="40" show-word-limit placeholder="例如：查看磁盘使用情况" />
        </UiFormField>
        <UiFormField label="指令" required>
          <UiInput v-model="form.command" type="textarea" :rows="4" placeholder="例如：df -h" />
        </UiFormField>
        <UiFormField label="备注（可选）">
          <UiInput
            v-model="form.remark"
            type="textarea"
            :rows="2"
            placeholder="补充说明这条常用指令的作用"
          />
        </UiFormField>
      </div>
    </component>
  </div>
</template>

<style scoped>
.preset-panel {
  display: flex;
  flex-direction: column;
}

.preset-empty {
  padding-top: 18px;
}

.preset-scroll {
  max-height: 430px;
  padding-top: 10px;
}

.preset-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding-bottom: 4px;
}

.command-form { display: grid; gap: 20px; }
</style>
