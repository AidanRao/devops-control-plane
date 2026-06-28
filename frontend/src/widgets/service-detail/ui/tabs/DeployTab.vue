<script setup lang="ts">
import { computed } from 'vue'
import { ElButton, ElInput, ElOption, ElSelect } from 'element-plus'
import type { DockerService } from '@/entities/service'

const props = defineProps<{
  service: DockerService | null
  imageTag: string
  buildBranch: string
  buildTag: string
  imageBuildBranches: string[]
  deploying: boolean
  buildingImage: boolean
  branchesLoading: boolean
}>()

const emit = defineEmits<{
  'update:imageTag': [value: string]
  'update:buildBranch': [value: string]
  'update:buildTag': [value: string]
  deploy: []
  build: []
  loadBranches: []
}>()

const localImageTag = computed({
  get: () => props.imageTag,
  set: (val) => emit('update:imageTag', val),
})

const localBuildBranch = computed({
  get: () => props.buildBranch,
  set: (val) => emit('update:buildBranch', val),
})

const localBuildTag = computed({
  get: () => props.buildTag,
  set: (val) => emit('update:buildTag', val),
})

const resolvedPreview = computed(() => {
  if (!props.service || !props.imageTag.trim()) return ''
  return `${props.service.image_repository}:${props.imageTag.trim()}`
})

const buildImagePreview = computed(() => {
  if (!props.service || !props.buildTag.trim()) return ''
  return `${props.service.image_repository}:${props.buildTag.trim()}`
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

    <div v-if="service?.build_enabled" class="deploy-section">
      <h3 class="section-title">构建镜像</h3>
      <div class="build-form">
        <ElSelect
          v-model="localBuildBranch"
          placeholder="选择分支"
          :loading="branchesLoading"
          :disabled="buildingImage"
        >
          <ElOption v-for="branch in imageBuildBranches" :key="branch" :label="branch" :value="branch" />
        </ElSelect>
        <ElInput
          v-model="localBuildTag"
          placeholder="镜像 tag"
          :disabled="buildingImage"
          @keyup.enter="emit('build')"
        />
        <ElButton :loading="branchesLoading" :disabled="buildingImage" @click="emit('loadBranches')">刷新分支</ElButton>
        <ElButton type="primary" :loading="buildingImage" @click="emit('build')">构建并推送</ElButton>
      </div>
      <div class="deploy-preview">{{ buildImagePreview || service?.image_repository || '-' }}</div>
    </div>
  </div>
</template>
