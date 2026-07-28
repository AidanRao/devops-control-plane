<script setup lang="ts">
import { DocumentCopy } from '@element-plus/icons-vue'
import { ElButton } from 'element-plus'
import { notify } from '@/shared/lib/uiFeedback'
import type { ServiceCreateForm } from '@/features/services/config/model/serviceConfigForm'

const props = defineProps<{
  form: ServiceCreateForm
  compose: string
  agentName: string
}>()

async function copyCompose() {
  try {
    await navigator.clipboard.writeText(props.compose)
    notify.success('Compose 配置已复制')
  } catch {
    notify.error('复制失败，请手动复制')
  }
}
</script>

<template>
  <aside class="service-create-preview">
    <section class="service-preview-card">
      <div class="service-preview-card__head">
        <div><p>SUMMARY</p><h2>配置摘要</h2></div>
      </div>
      <dl class="service-preview-summary">
        <div><dt>服务名称</dt><dd>{{ form.name || '-' }}</dd></div>
        <div><dt>容器名称</dt><dd>{{ form.containerBaseName || '-' }}</dd></div>
        <div><dt>默认 Agent</dt><dd>{{ agentName || '-' }}</dd></div>
        <div><dt>镜像仓库</dt><dd>{{ form.imageRepositoryName || '-' }}</dd></div>
        <div><dt>构建方式</dt><dd>{{ form.buildEnabled ? '从 Git 构建' : '使用已有镜像' }}</dd></div>
        <div><dt>端口</dt><dd>{{ form.ports.filter(row => row.host && row.container).map(row => `${row.host}:${row.container}`).join(', ') || '-' }}</dd></div>
        <div><dt>网络</dt><dd>{{ form.networkNames.length ? form.networkNames.join(', ') : '-' }}</dd></div>
        <div><dt>资源</dt><dd>{{ form.memoryLimitMb || form.cpuLimit ? `${form.memoryLimitMb || '不限'} MB / ${form.cpuLimit || '不限'} CPU` : '-' }}</dd></div>
      </dl>
    </section>

    <section class="service-preview-card service-preview-compose">
      <div class="service-preview-card__head">
        <div><p>DOCKER COMPOSE</p><h2>Compose 预览</h2></div>
        <ElButton :icon="DocumentCopy" size="small" @click="copyCompose">复制</ElButton>
      </div>
      <pre><code>{{ compose }}</code></pre>
    </section>
  </aside>
</template>
