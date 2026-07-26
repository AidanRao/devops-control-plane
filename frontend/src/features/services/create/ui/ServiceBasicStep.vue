<script setup lang="ts">
import { ElInput, ElOption, ElSelect } from 'element-plus'
import type { AgentInfo } from '@/entities/agent'
import type { ImageRepository } from '@/entities/image-registry'
import type { ServiceCreateForm } from '@/features/services/config/model/serviceConfigForm'

const props = defineProps<{
  form: ServiceCreateForm
  agents: AgentInfo[]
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
      <span>定义服务身份与 production 运行目标</span>
    </div>

    <div class="service-create-field-grid">
      <label class="service-create-field">
        <span>服务名称 <em>*</em></span>
        <ElInput v-model="form.name" :disabled="disabled" placeholder="例如 user-service" />
        <small>项目内用于识别该服务的名称。</small>
      </label>
      <label class="service-create-field">
        <span>production 运行 Agent <em>*</em></span>
        <ElSelect v-model="form.agentId" filterable :disabled="disabled" placeholder="选择运行 Agent">
          <ElOption
            v-for="agent in agents"
            :key="agent.device_id"
            :label="agent.remark || agent.device_id"
            :value="agent.device_id"
          />
        </ElSelect>
        <small>服务创建后可在 Settings 中添加其他环境。</small>
      </label>
      <label class="service-create-field">
        <span>容器基础名 <em>*</em></span>
        <ElInput v-model="form.containerBaseName" :disabled="disabled" placeholder="例如 user-service" />
        <small>后端会结合项目与 production 生成实际容器名。</small>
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

  </section>
</template>
