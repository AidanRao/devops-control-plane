<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowLeft, Refresh } from '@element-plus/icons-vue'
import {
  fetchImageRepositoryDetail,
  fetchImageTags,
  syncImageTags,
  type ImageRepositoryDetail,
  type ImageTag,
} from '@/entities/image-registry'
import {
  buildImageTagRows,
  type ImageTagRow,
} from '@/features/image-registries/repository-detail/model/tagRows'

const props = defineProps<{ repositoryId: string }>()
const router = useRouter()
const detail = ref<ImageRepositoryDetail | null>(null)
const tags = ref<ImageTag[]>([])
const loading = ref(false)
const syncing = ref(false)
const notFound = ref(false)
const tagRows = computed(() => buildImageTagRows(tags.value))

function errorMessage(error: any, fallback: string) {
  const detail = error?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (detail?.message) return detail.message
  return error?.message || fallback
}

async function loadPage() {
  loading.value = true
  notFound.value = false
  try {
    ;[detail.value, tags.value] = await Promise.all([
      fetchImageRepositoryDetail(props.repositoryId),
      fetchImageTags(props.repositoryId),
    ])
  } catch (error: any) {
    if (error?.response?.status === 404) notFound.value = true
    else ElMessage.error(errorMessage(error, '加载仓库详情失败'))
  } finally {
    loading.value = false
  }
}

async function syncTags() {
  syncing.value = true
  try {
    tags.value = await syncImageTags(props.repositoryId)
    ElMessage.success('Tag 已同步')
  } catch (error) {
    ElMessage.error(errorMessage(error, '同步 Tag 失败'))
  } finally {
    syncing.value = false
  }
}

function tagSpanMethod({ row, columnIndex }: { row: ImageTagRow; columnIndex: number }) {
  if (columnIndex !== 0) return [1, 1]
  return row.tagRowspan ? [row.tagRowspan, 1] : [0, 0]
}

function formatSize(bytes: number) {
  if (!bytes) return '-'
  const megabytes = bytes / 1024 / 1024
  return `${megabytes >= 10 ? megabytes.toFixed(1) : megabytes.toFixed(2)} MB`
}

function formatTime(value?: string | null) {
  return value ? new Date(value).toLocaleString() : '-'
}

onMounted(loadPage)
watch(() => props.repositoryId, loadPage)
</script>

<template>
  <main v-loading="loading" class="detail-page">
    <el-empty v-if="notFound" description="仓库不存在或已被删除">
      <el-button type="primary" @click="router.push({ name: 'image-registries' })">返回仓库目录</el-button>
    </el-empty>

    <template v-else-if="detail">
      <header class="detail-header">
        <div>
          <button class="back-link" @click="router.push({ name: 'image-registries' })">
            <el-icon><ArrowLeft /></el-icon> 镜像仓库
          </button>
          <div class="breadcrumb">{{ detail.registry.name }} / {{ detail.namespace.name }}</div>
          <h1>{{ detail.repository.name }}</h1>
          <code>{{ detail.repository.full_name }}</code>
        </div>
        <el-button type="primary" :icon="Refresh" :loading="syncing" @click="syncTags">同步 Tag</el-button>
      </header>

      <div class="detail-grid">
        <section class="panel services-panel">
          <div class="panel-head">
            <div><p class="panel-kicker">USAGE</p><h2>关联服务</h2></div>
            <span class="count-badge">{{ detail.services.length }}</span>
          </div>
          <div v-if="detail.services.length" class="service-list">
            <router-link
              v-for="service in detail.services"
              :key="service.id"
              class="service-item"
              :to="{ name: 'service-detail', params: { projectId: service.project_id, serviceId: service.id } }"
            >
              <span class="service-avatar">{{ service.name.slice(0, 1).toUpperCase() }}</span>
              <span><strong>{{ service.name }}</strong><small>{{ service.project_name }}</small></span>
              <span class="service-arrow">→</span>
            </router-link>
          </div>
          <el-empty v-else :image-size="72" description="暂无关联服务" />
        </section>

        <section class="panel tags-panel">
          <div class="panel-head">
            <div><p class="panel-kicker">ARTIFACTS</p><h2>镜像版本</h2></div>
            <span class="count-badge">{{ tags.length }}</span>
          </div>
          <el-table
            :data="tagRows"
            row-key="key"
            :span-method="tagSpanMethod"
            stripe
            border
            class="tag-table"
          >
            <el-table-column
              prop="tag"
              label="Tag"
              min-width="150"
              class-name="tag-cell"
            />
            <el-table-column prop="platform" label="Platform" min-width="150" />
            <el-table-column label="Size" width="120">
              <template #default="{ row }">{{ formatSize(row.size_bytes) }}</template>
            </el-table-column>
            <el-table-column label="Build Time" min-width="190">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
          </el-table>
        </section>
      </div>
    </template>
  </main>
</template>

<style scoped>
.detail-page { min-height: 100%; padding: 28px; background: #f4f7fb; color: #172033; }
.detail-header { display: flex; align-items: flex-end; justify-content: space-between; gap: 24px; margin-bottom: 22px; }
.back-link { display: inline-flex; align-items: center; gap: 5px; margin: 0 0 14px; padding: 0; border: 0; background: none; color: #64748b; cursor: pointer; }
.back-link:hover { color: #2563eb; }
.breadcrumb { margin-bottom: 5px; color: #8a97aa; font-size: 12px; }
h1 { margin: 0 0 8px; font-size: 28px; letter-spacing: -.02em; }
code { color: #475569; font-family: "JetBrains Mono Variable", monospace; font-size: 13px; }
.detail-grid { display: grid; grid-template-columns: minmax(260px, 30%) minmax(0, 1fr); gap: 18px; align-items: start; }
.panel { overflow: hidden; background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; box-shadow: 0 10px 28px rgba(15, 23, 42, .04); }
.panel-head { display: flex; align-items: center; justify-content: space-between; padding: 18px 20px; border-bottom: 1px solid #edf1f6; }
.panel-kicker { margin: 0 0 4px; color: #2563eb; font-size: 10px; font-weight: 800; letter-spacing: .14em; }
h2 { margin: 0; font-size: 16px; }
.count-badge { min-width: 25px; height: 25px; display: grid; place-items: center; border-radius: 999px; color: #475569; background: #eef2f7; font-size: 12px; font-weight: 700; }
.service-list { display: grid; gap: 8px; padding: 12px; }
.service-item { display: grid; grid-template-columns: 36px minmax(0, 1fr) auto; align-items: center; gap: 10px; padding: 10px; border: 1px solid #edf1f6; border-radius: 9px; color: inherit; text-decoration: none; transition: border-color .15s, transform .15s; }
.service-item:hover { border-color: #bfdbfe; transform: translateY(-1px); }
.service-avatar { width: 36px; height: 36px; display: grid; place-items: center; border-radius: 9px; color: #1d4ed8; background: #dbeafe; font-weight: 800; }
.service-item > span:nth-child(2) { min-width: 0; display: grid; gap: 3px; }
.service-item strong, .service-item small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.service-item strong { font-size: 13px; }
.service-item small { color: #8491a5; font-size: 12px; }
.service-arrow { color: #94a3b8; }
.tag-table { border: 0; }
:deep(.tag-table .tag-cell) { font-family: "JetBrains Mono Variable", monospace; font-weight: 650; }
@media (max-width: 900px) { .detail-grid { grid-template-columns: 1fr; } }
@media (max-width: 640px) {
  .detail-page { padding: 18px 12px; }
  .detail-header { align-items: flex-start; flex-direction: column; }
}
</style>
