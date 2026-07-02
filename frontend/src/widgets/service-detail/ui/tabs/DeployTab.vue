<script setup lang="ts">
import { computed } from 'vue'
import { ElButton, ElInput, ElOption, ElSelect, ElTag, ElTable, ElTableColumn } from 'element-plus'
import type { Deployment } from '@/entities/deployment'
import type { DockerService, ServiceEnvironment } from '@/entities/service'

const props = defineProps<{
  service: DockerService | null
  deployments: Deployment[]
  environments: ServiceEnvironment[]
  environmentName: string
  imageTag: string
  deploying: boolean
}>()

const emit = defineEmits<{
  'update:environmentName': [value: string]
  'update:imageTag': [value: string]
  deploy: []
  rollback: [deployment: Deployment]
}>()

const localEnvironmentName = computed({
  get: () => props.environmentName,
  set: (value) => emit('update:environmentName', value),
})

const localImageTag = computed({
  get: () => props.imageTag,
  set: (value) => emit('update:imageTag', value),
})

const resolvedPreview = computed(() => {
  if (!props.service || !props.imageTag.trim()) return ''
  return `${props.service.image_repository}:${props.imageTag.trim()}`
})

function statusType(status: string): 'success' | 'warning' | 'danger' | 'info' {
  if (status === 'Succeeded') return 'success'
  if (status === 'Failed') return 'danger'
  if (status === 'Running' || status === 'Pending') return 'warning'
  return 'info'
}
</script>

<template>
  <div class="deploy-content">
    <section class="detail-section">
      <h3 class="section-title">手动发布</h3>
      <div class="deploy-form">
        <ElSelect v-model="localEnvironmentName" placeholder="选择环境" :disabled="deploying" style="width: 150px">
          <ElOption
            v-for="environment in environments"
            :key="environment.environment_name"
            :label="environment.environment_name"
            :value="environment.environment_name"
          />
        </ElSelect>
        <ElInput
          v-model="localImageTag"
          placeholder="输入镜像 tag"
          :disabled="deploying"
          @keyup.enter="emit('deploy')"
        />
        <ElButton type="primary" :loading="deploying" @click="emit('deploy')">发布</ElButton>
      </div>
      <div class="deploy-preview">{{ resolvedPreview || service?.image_repository || '-' }}</div>
    </section>

    <section class="detail-section">
      <h3 class="section-title">发布规则</h3>
      <div class="empty-state">发布规则配置待接入</div>
    </section>

    <section class="detail-section">
      <h3 class="section-title">发布历史</h3>
      <ElTable v-if="deployments.length" :data="deployments" size="small">
        <ElTableColumn prop="image_tag" label="镜像标签" min-width="140" />
        <ElTableColumn prop="environment_name" label="环境" width="110" />
        <ElTableColumn label="状态" width="110">
          <template #default="{ row }">
            <ElTag size="small" :type="statusType(row.status)">{{ row.status }}</ElTag>
          </template>
        </ElTableColumn>
        <ElTableColumn prop="container_name" label="容器名" min-width="220" show-overflow-tooltip />
        <ElTableColumn prop="created_at" label="发布时间" width="180" />
        <ElTableColumn label="操作" width="120">
          <template #default="{ row }">
            <a @click="emit('rollback', row)">回滚到此版本</a>
          </template>
        </ElTableColumn>
      </ElTable>
      <div v-else class="empty-state">暂无发布记录</div>
    </section>
  </div>
</template>
