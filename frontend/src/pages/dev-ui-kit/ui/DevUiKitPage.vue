<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  UiButton,
  UiConfirmDialog,
  UiFormField,
  UiInput,
  UiModal,
  UiSelect,
  UiSettingsSection,
  UiSheet,
  UiSkeleton,
} from '@/shared/ui'
import { confirm, notify } from '@/shared/lib/uiFeedback'

const modalOpen = ref(false)
const sheetOpen = ref(false)
const confirmOpen = ref(false)
const settingsOpen = ref(false)
const saving = ref(false)
const name = ref('')
const environment = ref('production')
const savedName = ref('api-service')
const dirty = computed(() => name.value !== savedName.value)

const environmentOptions = [
  { label: 'Production', value: 'production' },
  { label: 'Staging', value: 'staging' },
  { label: 'Development', value: 'development' },
]

async function showPromiseConfirm() {
  const accepted = await confirm({
    title: '删除测试资源？',
    description: '此示例用于检查嵌套确认框和焦点恢复。',
    confirmText: '删除资源',
    tone: 'danger',
  })
  notify.info(accepted ? '已确认删除' : '已取消删除')
}

async function saveExample(close: () => void) {
  saving.value = true
  await new Promise(resolve => window.setTimeout(resolve, 600))
  savedName.value = name.value
  saving.value = false
  close()
  notify.success('示例配置已保存')
}
</script>

<template>
  <main class="ui-kit">
    <header class="ui-kit__hero">
      <p>DEVELOPMENT ONLY</p>
      <h1>Control Plane UI Kit</h1>
      <span>Vercel-inspired light surfaces built with Vue, Reka UI and Geist.</span>
    </header>

    <section class="ui-kit__section">
      <div class="ui-kit__section-head">
        <div><h2>Buttons</h2><p>Primary actions stay black; semantic color is reserved for state.</p></div>
      </div>
      <div class="ui-kit__row">
        <UiButton variant="primary">Primary</UiButton>
        <UiButton>Secondary</UiButton>
        <UiButton variant="ghost">Ghost</UiButton>
        <UiButton variant="danger">Delete</UiButton>
        <UiButton variant="primary" loading>Saving</UiButton>
        <UiButton disabled>Disabled</UiButton>
      </div>
    </section>

    <section class="ui-kit__section">
      <div class="ui-kit__section-head">
        <div><h2>Form controls</h2><p>Labels, help text and errors use one vertical rhythm.</p></div>
      </div>
      <div class="ui-kit__form-grid">
        <UiFormField label="Service name" description="Used for service discovery." required>
          <UiInput v-model="name" placeholder="api-service" />
        </UiFormField>
        <UiFormField label="Environment">
          <UiSelect v-model="environment" :options="environmentOptions" />
        </UiFormField>
        <UiFormField label="Invalid value" error="A value is required.">
          <UiInput model-value="" placeholder="Required" />
        </UiFormField>
      </div>
    </section>

    <section class="ui-kit__section">
      <div class="ui-kit__section-head">
        <div><h2>Overlays & feedback</h2><p>Open each surface to inspect focus, stacking and responsive behavior.</p></div>
      </div>
      <div class="ui-kit__row">
        <UiButton @click="modalOpen = true">Open Modal</UiButton>
        <UiButton @click="sheetOpen = true">Open Sheet</UiButton>
        <UiButton @click="confirmOpen = true">Open Confirm</UiButton>
        <UiButton @click="showPromiseConfirm">Promise Confirm</UiButton>
        <UiButton @click="notify.success('Deployment created')">Success Toast</UiButton>
        <UiButton @click="notify.error('Deployment failed', { description: 'Open logs for details.' })">Error Toast</UiButton>
      </div>
    </section>

    <UiSettingsSection
      title="Service identity"
      description="A production example of a read-only settings card opening an editor Sheet."
      footer-text="Changes apply to all environments."
      :editing="settingsOpen"
      :dirty="dirty"
      :saving="saving"
      @edit="settingsOpen = true"
      @cancel="settingsOpen = false"
      @save="saveExample(() => { settingsOpen = false })"
    >
      <dl class="ui-kit__definition">
        <div><dt>Name</dt><dd>{{ savedName }}</dd></div>
        <div><dt>Environment</dt><dd>{{ environment }}</dd></div>
      </dl>
      <template #editor>
        <UiFormField label="Service name" required>
          <UiInput v-model="name" />
        </UiFormField>
      </template>
    </UiSettingsSection>

    <section class="ui-kit__section">
      <div class="ui-kit__section-head"><div><h2>Skeletons</h2><p>Loading placeholders mirror the final structure.</p></div></div>
      <div class="ui-kit__skeletons">
        <UiSkeleton :lines="3" />
        <UiSkeleton variant="rect" height="120px" />
      </div>
    </section>

    <UiModal
      v-model:open="modalOpen"
      title="Create deployment"
      description="Review the target before creating a deployment."
      :dirty="dirty"
      confirm-text="Create deployment"
      @confirm="modalOpen = false; notify.success('Deployment created')"
    >
      <div class="ui-kit__stack">
        <UiFormField label="Service name"><UiInput v-model="name" /></UiFormField>
        <UiFormField label="Environment"><UiSelect v-model="environment" :options="environmentOptions" /></UiFormField>
      </div>
    </UiModal>

    <UiSheet
      v-model:open="sheetOpen"
      title="Edit service"
      description="The original page remains visible behind this editor."
      :dirty="dirty"
      :busy="saving"
      confirm-text="Save changes"
      @confirm="saveExample(() => { sheetOpen = false })"
    >
      <div class="ui-kit__stack">
        <UiFormField label="Service name"><UiInput v-model="name" /></UiFormField>
        <UiSkeleton :lines="4" />
      </div>
    </UiSheet>

    <UiConfirmDialog
      v-model:open="confirmOpen"
      title="Delete deployment?"
      description="This action cannot be undone."
      confirm-text="Delete deployment"
      tone="danger"
      @confirm="confirmOpen = false; notify.success('Deployment deleted')"
    />
  </main>
</template>

<style scoped>
.ui-kit { min-height: 100%; box-sizing: border-box; padding: 48px; color: var(--ui-text); background: #f7f7f7; }
.ui-kit__hero { max-width: 760px; margin: 0 auto 40px; }
.ui-kit__hero p { margin: 0 0 10px; font: 600 11px/1 var(--app-font-mono); letter-spacing: .14em; color: var(--ui-text-secondary); }
.ui-kit__hero h1 { margin: 0; font-size: clamp(32px, 5vw, 52px); line-height: 1.05; letter-spacing: -.05em; }
.ui-kit__hero span { display: block; margin-top: 16px; font-size: 15px; line-height: 24px; color: var(--ui-text-secondary); }
.ui-kit__section,
.ui-kit :deep(.ui-settings-section) { max-width: 960px; margin: 0 auto 24px; }
.ui-kit__section { padding: 24px; background: var(--ui-bg); border: 1px solid var(--ui-border); border-radius: var(--ui-radius-lg); }
.ui-kit__section-head { display: flex; justify-content: space-between; gap: 24px; margin-bottom: 22px; }
.ui-kit__section h2 { margin: 0; font-size: 17px; }
.ui-kit__section p { margin: 5px 0 0; font-size: 13px; color: var(--ui-text-secondary); }
.ui-kit__row { display: flex; flex-wrap: wrap; gap: 10px; }
.ui-kit__form-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 20px; }
.ui-kit__stack,
.ui-kit__skeletons { display: grid; gap: 20px; }
.ui-kit__skeletons { grid-template-columns: 1fr 1fr; }
.ui-kit__definition { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin: 0; }
.ui-kit__definition div { padding: 12px; border: 1px solid var(--ui-border); border-radius: var(--ui-radius-sm); }
.ui-kit__definition dt { font-size: 12px; color: var(--ui-text-secondary); }
.ui-kit__definition dd { margin: 5px 0 0; font: 500 13px/1.4 var(--app-font-mono); }
@media (max-width: 720px) {
  .ui-kit { padding: 28px 16px; }
  .ui-kit__form-grid,
  .ui-kit__skeletons { grid-template-columns: 1fr; }
}
</style>

