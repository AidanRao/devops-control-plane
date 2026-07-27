<script setup lang="ts">
import type { ServiceCreateForm } from '@/features/services/config/model/serviceConfigForm'

defineProps<{
  form: ServiceCreateForm
  agentName: string
  buildAgentName: string
}>()
</script>

<template>
  <section class="service-create-section">
    <div class="service-create-section__heading">
      <div>
        <p>STEP 5</p>
        <h2>预览并创建</h2>
      </div>
      <span>确认以下配置后创建服务</span>
    </div>

    <div class="service-review-group">
      <h3>基础信息</h3>
      <dl class="service-review-grid">
        <div><dt>服务名称</dt><dd>{{ form.name || '-' }}</dd></div>
        <div><dt>容器名称</dt><dd>{{ form.containerBaseName || '-' }}</dd></div>
        <div><dt>默认 Agent</dt><dd>{{ agentName || '-' }}</dd></div>
        <div><dt>镜像仓库</dt><dd>{{ form.imageRepositoryName || '-' }}</dd></div>
      </dl>
    </div>

    <div class="service-review-group">
      <h3>镜像构建</h3>
      <dl class="service-review-grid">
        <div><dt>构建方式</dt><dd>{{ form.buildEnabled ? '从 Git 构建' : '使用已有镜像' }}</dd></div>
        <template v-if="form.buildEnabled">
          <div><dt>构建 Agent</dt><dd>{{ buildAgentName || '-' }}</dd></div>
          <div><dt>GitHub 仓库</dt><dd>{{ form.githubRepositoryFullName || '-' }}</dd></div>
          <div><dt>Production 分支</dt><dd>{{ form.branchMatchValues[0] || '-' }}</dd></div>
          <div><dt>Dockerfile</dt><dd>{{ form.dockerfilePath || '-' }}</dd></div>
          <div><dt>构建上下文</dt><dd>{{ form.buildContextDir || '-' }}</dd></div>
          <div><dt>多平台构建</dt><dd>{{ form.multiPlatformBuildEnabled ? '是' : '否' }}</dd></div>
          <div v-if="form.multiPlatformBuildEnabled">
            <dt>构建平台</dt>
            <dd>{{ form.buildPlatforms.join(', ') }}</dd>
          </div>
          <div><dt>最长构建时间</dt><dd>{{ form.buildTimeoutMinutes }} 分钟</dd></div>
        </template>
      </dl>
    </div>

    <div class="service-review-group">
      <h3>运行配置</h3>
      <dl class="service-review-grid">
        <div><dt>端口映射</dt><dd>{{ form.ports.length ? form.ports.map(row => `${row.host}:${row.container}`).join(', ') : '-' }}</dd></div>
        <div><dt>环境变量</dt><dd>{{ form.env.filter(row => row.key).length }} 项</dd></div>
        <div><dt>卷挂载</dt><dd>{{ form.volumes.filter(row => row.source && row.target).length }} 项</dd></div>
        <div><dt>Docker Network</dt><dd>{{ form.networkNames.length ? form.networkNames.join(', ') : '-' }}</dd></div>
        <div><dt>资源限制</dt><dd>{{ form.memoryLimitMb || form.cpuLimit ? `${form.memoryLimitMb || '不限'} MB / ${form.cpuLimit || '不限'} CPU` : '不限制' }}</dd></div>
        <div><dt>重启策略</dt><dd>{{ form.restartPolicy || '-' }}</dd></div>
        <div><dt>健康检查</dt><dd>{{ form.healthCheckEnabled ? `${form.healthCheckPath} :${form.healthCheckPort}` : '跳过' }}</dd></div>
      </dl>
    </div>
  </section>
</template>
