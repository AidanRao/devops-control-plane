<script setup lang="ts">
import { ElInput, ElOption, ElSelect, ElSwitch } from 'element-plus'
import type { AgentInfo } from '@/api/agents'
import type { ServiceConfigForm } from '@/features/services/config/model/serviceConfigForm'

defineProps<{
  form: ServiceConfigForm
  agents: AgentInfo[]
  disabled: boolean
}>()
</script>

<template>
  <section class="service-create-section">
    <div class="service-create-section__heading">
      <div>
        <p>STEP 2</p>
        <h2>镜像构建</h2>
      </div>
      <span>选择直接使用镜像，或从 Git 构建并推送</span>
    </div>

    <div class="service-build-toggle">
      <div>
        <strong>从 Git 仓库构建镜像</strong>
        <p>关闭后将直接使用镜像仓库中已有的镜像版本。</p>
      </div>
      <ElSwitch v-model="form.buildEnabled" :disabled="disabled" />
    </div>

    <div v-if="form.buildEnabled" class="service-create-field-grid service-create-field-grid--build">
      <label class="service-create-field">
        <span>构建 Agent <em>*</em></span>
        <ElSelect v-model="form.buildAgentId" filterable :disabled="disabled" placeholder="选择构建 Agent">
          <ElOption
            v-for="agent in agents"
            :key="agent.device_id"
            :label="agent.remark || agent.device_id"
            :value="agent.device_id"
          />
        </ElSelect>
      </label>
      <label class="service-create-field service-create-field--wide">
        <span>Git 仓库 <em>*</em></span>
        <ElInput
          v-model="form.gitRepository"
          :disabled="disabled"
          placeholder="git@example.com:team/service.git"
        />
      </label>
      <label class="service-create-field">
        <span>默认分支 / Tag <em>*</em></span>
        <ElInput v-model="form.defaultGitBranch" :disabled="disabled" placeholder="main" />
        <small>后续手动构建时默认带出。</small>
      </label>
      <label class="service-create-field">
        <span>Dockerfile 路径 <em>*</em></span>
        <ElInput v-model="form.dockerfilePath" :disabled="disabled" placeholder="Dockerfile" />
        <small>相对于 Git 仓库根目录。</small>
      </label>
      <label class="service-create-field">
        <span>构建上下文 <em>*</em></span>
        <ElInput v-model="form.buildContextDir" :disabled="disabled" placeholder="." />
        <small>相对于 Git 仓库根目录。</small>
      </label>
    </div>

    <div v-else class="service-build-disabled">
      <strong>直接使用仓库镜像</strong>
      <span>{{ form.imageRepositoryName || '请先在基础信息中选择镜像仓库' }}</span>
    </div>
  </section>
</template>
