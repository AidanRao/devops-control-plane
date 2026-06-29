<script setup lang="ts">
import { computed } from 'vue'
import { ElButton, ElInput } from 'element-plus'
import type { DockerService } from '@/entities/service'

const props = defineProps<{
  service: DockerService | null
  imageTag: string
  deploying: boolean
}>()

const emit = defineEmits<{
  'update:imageTag': [value: string]
  deploy: []
}>()

const localImageTag = computed({
  get: () => props.imageTag,
  set: (val) => emit('update:imageTag', val),
})

const resolvedPreview = computed(() => {
  if (!props.service || !props.imageTag.trim()) return ''
  return `${props.service.image_repository}:${props.imageTag.trim()}`
})
</script>

<template>
  <div class="deploy-content">
    <div class="deploy-section">
      <h3 class="section-title">发布新版本</h3>
      <div class="deploy-form">
        <ElInput
          v-model="localImageTag"
          placeholder="输入镜像 tag"
          :disabled="deploying"
          @keyup.enter="emit('deploy')"
        />
        <ElButton type="primary" :loading="deploying" @click="emit('deploy')">发布</ElButton>
      </div>
      <div class="deploy-preview">{{ resolvedPreview || service?.image_repository || '-' }}</div>
    </div>
  </div>
</template>
