<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { ElButton, ElInput, ElOption, ElPagination, ElRadioButton, ElRadioGroup, ElSelect, ElTag } from 'element-plus'
import type { ImageBuild, ImageBuildBranch } from '@/entities/image-build'
import type { DockerService } from '@/entities/service'

const props = withDefaults(defineProps<{
  service: DockerService | null
  imageBuilds: ImageBuild[]
  page: number
  pageSize: number
  total: number
  buildBranch: string
  buildTag: string
  buildTagMode: 'Auto' | 'Manual'
  imageBuildBranches: ImageBuildBranch[]
  buildingImage: boolean
  branchesLoading: boolean
  readOnly?: boolean
}>(), { readOnly: false })

const emit = defineEmits<{
  'update:buildBranch': [value: string]
  'update:buildTag': [value: string]
  'update:buildTagMode': [value: 'Auto' | 'Manual']
  build: []
  loadBranches: []
  'page-change': [page: number]
}>()

const router = useRouter()

const localBuildBranch = computed({
  get: () => props.buildBranch,
  set: (value) => emit('update:buildBranch', value),
})

const localBuildTag = computed({
  get: () => props.buildTag,
  set: (value) => emit('update:buildTag', value),
})

const localBuildTagMode = computed({
  get: () => props.buildTagMode,
  set: (value) => emit('update:buildTagMode', value),
})

const selectedBranch = computed(() => props.imageBuildBranches.find((branch) => branch.name === props.buildBranch))

const buildImagePreview = computed(() => {
  if (!props.service) return ''
  if (props.buildTagMode === 'Auto') {
    return selectedBranch.value?.short_commit
      ? `${props.service.image_repository}:<构建号>-${selectedBranch.value.short_commit}`
      : `${props.service.image_repository}:<构建号>-<commit>`
  }
  if (!props.buildTag.trim()) return ''
  return `${props.service.image_repository}:${props.buildTag.trim()}`
})

function statusType(status: string): 'success' | 'warning' | 'danger' | 'info' {
  if (status === 'Succeeded') return 'success'
  if (status === 'Failed' || status === 'Rejected') return 'danger'
  if (status === 'Running' || status === 'Pending') return 'warning'
  return 'info'
}

function viewBuild(buildId: string) {
  router.push({ name: 'image-build-detail', params: { buildId } })
}

function shortCommit(build: ImageBuild) {
  return build.commit_sha ? build.commit_sha.slice(0, 7) : '-'
}
</script>

<template>
  <div class="builds-content">
    <section v-if="!readOnly" class="detail-section">
      <h3 class="section-title">手动构建</h3>
      <div v-if="service?.build.enabled" class="build-form">
        <ElSelect
          v-model="localBuildBranch"
          placeholder="选择分支"
          :loading="branchesLoading"
          :disabled="buildingImage"
        >
          <ElOption
            v-for="branch in imageBuildBranches"
            :key="branch.name"
            :label="branch.name"
            :value="branch.name"
          >
            <div class="branch-option">
              <span>{{ branch.name }}</span>
              <span class="branch-commit">{{ branch.short_commit }}</span>
            </div>
          </ElOption>
        </ElSelect>
        <ElRadioGroup v-model="localBuildTagMode" :disabled="buildingImage">
          <ElRadioButton label="Auto">自动 tag</ElRadioButton>
          <ElRadioButton label="Manual">手动 tag</ElRadioButton>
        </ElRadioGroup>
        <ElInput
          v-if="buildTagMode === 'Manual'"
          v-model="localBuildTag"
          placeholder="镜像 tag"
          :disabled="buildingImage"
          @keyup.enter="emit('build')"
        />
        <ElButton :loading="branchesLoading" :disabled="buildingImage" @click="emit('loadBranches')">刷新分支</ElButton>
        <ElButton type="primary" :loading="buildingImage" @click="emit('build')">构建并推送</ElButton>
      </div>
      <div v-else class="empty-state">当前服务未启用镜像构建</div>
      <div class="deploy-preview">{{ buildImagePreview || service?.image_repository || '-' }}</div>
    </section>

    <section class="detail-section">
      <h3 class="section-title">构建规则</h3>
      <div class="empty-state">构建规则配置待接入</div>
    </section>

    <section class="detail-section">
      <h3 class="section-title">构建历史</h3>
      <div v-if="imageBuilds.length" class="builds-table">
        <table>
          <thead>
            <tr>
              <th>镜像标签</th>
              <th>构建号</th>
              <th>Commit</th>
              <th>触发</th>
              <th>分支</th>
              <th>状态</th>
              <th>构建时间</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="build in imageBuilds" :key="build.id">
              <td>{{ build.image_tag }}</td>
              <td>{{ build.build_number > 0 ? `#${build.build_number}` : '-' }}</td>
              <td class="font-mono">{{ shortCommit(build) }}</td>
              <td>{{ build.trigger_type || 'Manual' }}</td>
              <td>{{ build.git_branch }}</td>
              <td>
                <ElTag size="small" :type="statusType(build.status)">{{ build.status }}</ElTag>
              </td>
              <td>{{ build.created_at }}</td>
              <td class="table-actions">
                <a @click="viewBuild(build.id)">查看</a>
              </td>
            </tr>
          </tbody>
        </table>
        <ElPagination
          v-if="total > pageSize"
          class="builds-pagination"
          :current-page="page"
          :page-size="pageSize"
          :total="total"
          layout="total, prev, pager, next"
          background
          @current-change="(nextPage: number) => emit('page-change', nextPage)"
        />
      </div>
      <div v-else class="empty-state">暂无构建记录</div>
    </section>
  </div>
</template>
