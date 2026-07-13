<script setup lang="ts">
import { ElButton } from 'element-plus'

withDefaults(defineProps<{
  title: string
  description?: string
  footerText?: string
  editing?: boolean
  saving?: boolean
  editable?: boolean
}>(), {
  description: '',
  footerText: '管理此项服务配置',
  editing: false,
  saving: false,
  editable: true,
})

const emit = defineEmits<{
  edit: []
  cancel: []
  save: []
}>()
</script>

<template>
  <article class="settings-card">
    <div class="settings-card__body">
      <div class="settings-card__heading">
        <div>
          <h3>{{ title }}</h3>
          <p v-if="description">{{ description }}</p>
        </div>
        <slot name="header-actions" />
      </div>
      <div class="settings-card__content">
        <slot />
      </div>
    </div>
    <footer class="settings-card__footer">
      <div class="settings-card__footer-copy">
        <slot name="footer">{{ footerText }}</slot>
      </div>
      <div class="settings-card__actions">
        <slot name="actions" />
        <template v-if="editable">
          <ElButton v-if="!editing" size="small" @click="emit('edit')">编辑</ElButton>
          <template v-else>
            <ElButton size="small" @click="emit('cancel')">取消</ElButton>
            <ElButton class="settings-card__save" size="small" :loading="saving" @click="emit('save')">
              保存
            </ElButton>
          </template>
        </template>
      </div>
    </footer>
  </article>
</template>

<style scoped>
.settings-card {
  overflow: hidden;
  background: #fff;
  border: 1px solid #eaeaea;
  border-radius: 10px;
  box-shadow: 0 1px 2px rgb(0 0 0 / 2%);
}

.settings-card__body {
  padding: 24px;
}

.settings-card__heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
}

.settings-card__heading h3 {
  margin: 0;
  font-size: 17px;
  font-weight: 600;
  line-height: 1.35;
  color: #18181b;
  letter-spacing: -0.01em;
}

.settings-card__heading p {
  max-width: 720px;
  margin: 8px 0 0;
  font-size: 13px;
  line-height: 1.6;
  color: #52525b;
}

.settings-card__content {
  margin-top: 18px;
}

.settings-card__footer {
  display: flex;
  min-height: 56px;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  box-sizing: border-box;
  padding: 10px 24px;
  background: #fafafa;
  border-top: 1px solid #eaeaea;
}

.settings-card__footer-copy {
  min-width: 0;
  font-size: 12px;
  line-height: 1.5;
  color: #71717a;
}

.settings-card__actions {
  display: flex;
  flex: 0 0 auto;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
}

.settings-card__actions :deep(.el-button + .el-button) {
  margin-left: 0;
}

.settings-card :deep(.el-button) {
  min-height: 32px;
  padding: 0 12px;
  color: #18181b;
  background: #fff;
  border-color: #e4e4e7;
  border-radius: 8px;
  box-shadow: 0 1px 2px rgb(0 0 0 / 4%);
}

.settings-card :deep(.el-button:hover),
.settings-card :deep(.el-button:focus) {
  color: #18181b;
  background: #fafafa;
  border-color: #d4d4d8;
}

.settings-card :deep(.el-button.is-circle) {
  padding: 8px;
  border-radius: 50%;
}

.settings-card__save {
  color: #fff !important;
  background: #18181b !important;
  border-color: #18181b !important;
}

.settings-card__save:hover,
.settings-card__save:focus {
  color: #fff !important;
  background: #27272a !important;
  border-color: #27272a !important;
}

@media (max-width: 640px) {
  .settings-card__body {
    padding: 20px;
  }

  .settings-card__footer {
    align-items: flex-start;
    flex-direction: column;
    padding: 12px 20px;
  }

  .settings-card__actions {
    width: 100%;
  }
}
</style>
