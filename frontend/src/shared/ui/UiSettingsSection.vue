<script setup lang="ts">
import UiButton from './UiButton.vue'
import UiSheet from './UiSheet.vue'

const props = withDefaults(defineProps<{
  title: string
  description?: string
  footerText?: string
  editing?: boolean
  saving?: boolean
  dirty?: boolean
  editable?: boolean
  editorTitle?: string
}>(), {
  description: '',
  footerText: '管理此项服务配置',
  editing: false,
  saving: false,
  dirty: false,
  editable: true,
  editorTitle: '',
})

const emit = defineEmits<{
  edit: []
  cancel: []
  save: []
}>()
</script>

<template>
  <article class="ui-settings-section">
    <div class="ui-settings-section__body">
      <header class="ui-settings-section__header">
        <div>
          <h3>{{ title }}</h3>
          <p v-if="description">{{ description }}</p>
        </div>
        <slot name="header-actions" />
      </header>
      <div class="ui-settings-section__content"><slot /></div>
    </div>
    <footer class="ui-settings-section__footer">
      <div class="ui-settings-section__footer-copy"><slot name="footer">{{ footerText }}</slot></div>
      <div class="ui-settings-section__actions">
        <slot name="actions" />
        <UiButton v-if="editable" size="sm" @click="emit('edit')">编辑</UiButton>
      </div>
    </footer>
    <UiSheet
      v-if="$slots.editor"
      :open="editing"
      :title="editorTitle || `编辑${title}`"
      :description="description"
      :busy="saving"
      :dirty="dirty"
      confirm-text="保存更改"
      @cancel="emit('cancel')"
      @confirm="emit('save')"
    >
      <slot name="editor" />
      <template v-if="$slots['editor-actions']" #footer-leading>
        <slot name="editor-actions" />
      </template>
    </UiSheet>
  </article>
</template>

<style scoped>
.ui-settings-section {
  overflow: hidden;
  background: var(--ui-bg);
  border: 1px solid var(--ui-border);
  border-radius: var(--ui-radius-md);
  box-shadow: var(--ui-shadow-control);
}
.ui-settings-section__body { padding: 24px; }
.ui-settings-section__header { display: flex; align-items: flex-start; justify-content: space-between; gap: 20px; }
.ui-settings-section__header h3 { margin: 0; font-size: 17px; font-weight: 600; line-height: 1.35; color: var(--ui-text); letter-spacing: -.01em; }
.ui-settings-section__header p { max-width: 720px; margin: 8px 0 0; font-size: 13px; line-height: 1.6; color: var(--ui-text-secondary); }
.ui-settings-section__content { margin-top: 18px; }
.ui-settings-section__footer {
  display: flex;
  min-height: 56px;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  box-sizing: border-box;
  padding: 10px 24px;
  background: var(--ui-bg-subtle);
  border-top: 1px solid var(--ui-border);
}
.ui-settings-section__footer-copy { min-width: 0; font-size: 12px; line-height: 1.5; color: var(--ui-text-secondary); }
.ui-settings-section__actions { display: flex; flex: none; align-items: center; gap: 8px; }
@media (max-width: 640px) {
  .ui-settings-section__body { padding: 20px; }
  .ui-settings-section__footer { align-items: flex-start; flex-direction: column; padding: 12px 20px; }
  .ui-settings-section__actions { width: 100%; justify-content: flex-end; }
}
</style>
