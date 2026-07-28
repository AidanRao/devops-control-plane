<script setup lang="ts">
import { inject, ref, type Ref } from 'vue'
import { UiSettingsSection } from '@/shared/ui'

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

const configDirty = inject<Ref<boolean>>('service-config-dirty', ref(false))
</script>

<template>
  <UiSettingsSection
    :title="title"
    :description="description"
    :footer-text="footerText"
    :editing="editing"
    :saving="saving"
    :dirty="configDirty"
    :editable="editable"
    @edit="emit('edit')"
    @cancel="emit('cancel')"
    @save="emit('save')"
  >
    <template v-if="$slots['header-actions']" #header-actions>
      <slot name="header-actions" />
    </template>
    <template v-if="!editing">
      <slot />
    </template>
    <template #editor>
      <slot />
    </template>
    <template v-if="$slots.actions" #editor-actions>
      <slot name="actions" />
    </template>
    <template v-if="$slots.footer" #footer>
      <slot name="footer" />
    </template>
  </UiSettingsSection>
</template>
