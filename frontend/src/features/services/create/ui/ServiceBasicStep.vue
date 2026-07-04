<script setup lang="ts">
import { ElInput, ElOption, ElSelect, ElSwitch } from 'element-plus'
import type { AgentInfo } from '@/entities/agent'
import type { ImageRepository } from '@/entities/image-registry'
import type { ProjectEnvironment } from '@/entities/project'
import type { ServiceConfigForm } from '@/features/services/config/model/serviceConfigForm'

const props = defineProps<{
  form: ServiceConfigForm
  agents: AgentInfo[]
  projectEnvironments: ProjectEnvironment[]
  repositories: ImageRepository[]
  disabled: boolean
}>()

function selectRepository(repositoryId: string) {
  props.form.imageRepositoryName =
    props.repositories.find((repository) => repository.id === repositoryId)?.full_name ?? ''
}
</script>

<template>
  <section class="service-create-section">
    <div class="service-create-section__heading">
      <div>
        <p>STEP 1</p>
        <h2>基础信息</h2>
      </div>
      <span>定义服务身份及各环境运行目标</span>
    </div>

    <div class="service-create-field-grid">
      <label class="service-create-field">
        <span>服务名称 <em>*</em></span>
        <ElInput v-model="form.name" :disabled="disabled" placeholder="例如 user-service" />
        <small>项目内用于识别该服务的名称。</small>
      </label>
      <label class="service-create-field">
        <span>容器名称 <em>*</em></span>
        <ElInput v-model="form.containerName" :disabled="disabled" placeholder="例如 user-service" />
        <small>部署后 Docker 容器使用的名称。</small>
      </label>
      <label class="service-create-field">
        <span>镜像仓库 <em>*</em></span>
        <ElSelect
          v-model="form.imageRepositoryId"
          filterable
          :disabled="disabled"
          placeholder="选择镜像仓库"
          @change="selectRepository"
        >
          <ElOption
            v-for="repository in repositories"
            :key="repository.id"
            :label="repository.full_name"
            :value="repository.id"
          />
        </ElSelect>
        <small>已有镜像与构建产物都会使用该仓库。</small>
      </label>
    </div>

    <div class="service-runtime-group service-create-environments">
      <div class="service-runtime-group__head">
        <div><strong>服务环境</strong></div>
      </div>
      <div class="service-environment-table">
        <div class="service-entry-header service-entry-grid--environment-agents">
          <span>启用</span><span>环境</span><span>运行 Agent</span>
        </div>
        <div
          v-for="environment in form.environmentConfigs"
          :key="environment.environmentName"
          class="service-entry-row service-entry-grid--environment-agents"
        >
          <ElSwitch v-model="environment.enabled" :disabled="disabled" />
          <strong>
            {{ environment.environmentName }}
            <small v-if="projectEnvironments.find((item) => item.name === environment.environmentName)?.is_default">
              默认
            </small>
          </strong>
          <ElSelect
            v-model="environment.agentId"
            filterable
            clearable
            :disabled="disabled || !environment.enabled"
            placeholder="选择运行 Agent"
          >
            <ElOption
              v-for="agent in agents"
              :key="agent.device_id"
              :label="agent.remark || agent.device_id"
              :value="agent.device_id"
            />
          </ElSelect>
        </div>
        <div v-if="!form.environmentConfigs.length" class="service-entry-empty">当前项目还没有环境</div>
      </div>
    </div>
  </section>
</template>
