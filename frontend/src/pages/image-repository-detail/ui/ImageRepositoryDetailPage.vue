<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { notify } from '@/shared/lib/uiFeedback'
import { ArrowLeft, CopyDocument, Refresh } from '@element-plus/icons-vue'
import { Info } from 'lucide-vue-next'
import {
  fetchImageRegistryCatalog,
  fetchImageRepositoryDetail,
  fetchImageTags,
  syncImageTags,
  type ImageRegistryCatalogItem,
  type ImageRepositoryDetail,
  type ImageTag,
} from '@/entities/image-registry'
import {
  buildImageTagRows,
  paginateImageTags,
  type ImageTagRow,
} from '@/features/image-registries/repository-detail/model/tagRows'
import { useCopyText } from '@/shared/lib/clipboard'
import { formatAbsoluteTime } from '@/shared/lib/time'
import { UiRemarkTooltip, UiSkeleton } from '@/shared/ui'
import ImageRegistryTopBar from '@/widgets/image-registry/ui/ImageRegistryTopBar.vue'

const props = defineProps<{ repositoryId: string }>()
const router = useRouter()
const detail = ref<ImageRepositoryDetail | null>(null)
const catalog = ref<ImageRegistryCatalogItem[]>([])
const tags = ref<ImageTag[]>([])
const detailLoading = ref(false)
const detailLoaded = ref(false)
const tagsLoading = ref(false)
const tagsLoaded = ref(false)
const loading = computed(() => detailLoading.value || tagsLoading.value)
const detailInitialLoading = computed(() => !detailLoaded.value)
const tagsInitialLoading = computed(() => !tagsLoaded.value)
const syncing = ref(false)
const catalogLoading = ref(false)
const catalogError = ref('')
const notFound = ref(false)
const currentPage = ref(1)
const pageSize = ref(10)
const pageSizeOptions = [5, 10, 15]
const tagRows = computed(() => buildImageTagRows(
  paginateImageTags(tags.value, currentPage.value, pageSize.value),
))
const catalogRegistry = computed(() =>
  catalog.value.find(item => item.id === detail.value?.registry.id),
)
const availableNamespaces = computed(() => {
  if (catalogRegistry.value) return catalogRegistry.value.namespaces
  return detail.value ? [detail.value.namespace] : []
})
const availableRepositories = computed(() => {
  const namespace = catalogRegistry.value?.namespaces.find(
    item => item.id === detail.value?.namespace.id,
  )
  if (namespace) return namespace.repositories
  return detail.value ? [detail.value.repository] : []
})
const { copyText } = useCopyText()

function errorMessage(error: any, fallback: string) {
  const detail = error?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (detail?.message) return detail.message
  return error?.message || fallback
}

async function loadPage() {
  notFound.value = false
  currentPage.value = 1
  await Promise.all([loadDetail(), loadTags()])
}

async function loadCatalog() {
  catalogLoading.value = true
  catalogError.value = ''
  try {
    catalog.value = await fetchImageRegistryCatalog()
  } catch (error) {
    catalogError.value = errorMessage(error, '镜像仓库目录加载失败')
    notify.error(catalogError.value)
  } finally {
    catalogLoading.value = false
  }
}

async function loadDetail() {
  detailLoading.value = true
  try {
    detail.value = await fetchImageRepositoryDetail(props.repositoryId)
  } catch (error: any) {
    if (error?.response?.status === 404) notFound.value = true
    else notify.error(errorMessage(error, '加载仓库详情失败'))
  } finally {
    detailLoading.value = false
    detailLoaded.value = true
  }
}

async function loadTags() {
  tagsLoading.value = true
  try {
    tags.value = await fetchImageTags(props.repositoryId)
  } catch (error: any) {
    if (error?.response?.status !== 404) notify.error(errorMessage(error, '加载镜像 Tag 失败'))
  } finally {
    tagsLoading.value = false
    tagsLoaded.value = true
  }
}

function resetRepository() {
  detail.value = null
  tags.value = []
  detailLoaded.value = false
  tagsLoaded.value = false
  notFound.value = false
}

async function syncTags() {
  syncing.value = true
  try {
    tags.value = await syncImageTags(props.repositoryId)
    currentPage.value = 1
    notify.success('Tag 已同步')
  } catch (error) {
    notify.error(errorMessage(error, '同步 Tag 失败'))
  } finally {
    syncing.value = false
  }
}

function changePageSize() {
  currentPage.value = 1
}

function tagSpanMethod({ row, columnIndex }: { row: ImageTagRow; columnIndex: number }) {
  if (columnIndex !== 0 && columnIndex !== 5) return [1, 1]
  return row.tagRowspan ? [row.tagRowspan, 1] : [0, 0]
}

function formatSize(bytes: number) {
  if (!bytes) return '-'
  const megabytes = bytes / 1024 / 1024
  return `${megabytes >= 10 ? megabytes.toFixed(1) : megabytes.toFixed(2)} MB`
}

function imageAddress(tag: string) {
  return `${detail.value?.repository.full_name}:${tag}`
}

async function copyImageAddress(tag: string) {
  try {
    await copyText(imageAddress(tag))
    notify.success(`已复制 ${tag} 的镜像地址`)
  } catch {
    notify.error('复制失败，请手动复制镜像地址')
  }
}

function directoryQuery(registryId: string, namespaceId = '') {
  return {
    registryId,
    namespaceId: namespaceId || undefined,
  }
}

function returnToDirectory() {
  router.push({
    name: 'image-registries',
    query: detail.value
      ? directoryQuery(detail.value.registry.id, detail.value.namespace.id)
      : {},
  })
}

function selectRegistry(registryId: string) {
  router.push({
    name: 'image-registries',
    query: directoryQuery(registryId),
  })
}

function selectNamespace(namespaceId: string) {
  const registryId = detail.value?.registry.id
  if (!registryId) return
  router.push({
    name: 'image-registries',
    query: directoryQuery(registryId, namespaceId),
  })
}

function selectRepository(repositoryId: string) {
  router.push({
    name: 'image-repository-detail',
    params: { repositoryId },
  })
}

onMounted(() => {
  void Promise.all([loadCatalog(), loadPage()])
})
watch(() => props.repositoryId, () => {
  resetRepository()
  void loadPage()
})
</script>

<template>
  <div class="detail-shell">
    <ImageRegistryTopBar
      :catalog="catalog"
      :registry="detail?.registry || null"
      :namespace="detail?.namespace || null"
      :repository="detail?.repository || null"
      :namespaces="availableNamespaces"
      :repositories="availableRepositories"
      :initial-loading="detailInitialLoading"
      :catalog-loading="catalogLoading"
      :catalog-error="catalogError"
      show-detail-context
      @open-directory="selectRegistry(detail?.registry.id || '')"
      @select-registry="selectRegistry"
      @select-namespace="selectNamespace"
      @select-repository="selectRepository"
      @clear-namespace="selectRegistry(detail?.registry.id || '')"
      @clear-repository="selectNamespace(detail?.namespace.id || '')"
    />

    <main class="detail-page" :aria-busy="loading || undefined">
    <el-empty v-if="notFound" description="仓库不存在或已被删除">
      <el-button type="primary" @click="returnToDirectory">返回仓库目录</el-button>
    </el-empty>

    <template v-else-if="detailInitialLoading">
      <header class="detail-header" aria-hidden="true">
        <UiSkeleton variant="rect" width="126px" height="32px" />
        <UiSkeleton variant="rect" width="104px" height="32px" />
      </header>
      <section class="repository-hero repository-hero--skeleton" aria-hidden="true">
        <div class="repository-title repository-title--skeleton">
          <UiSkeleton width="210px" />
          <UiSkeleton width="260px" height="32px" />
          <UiSkeleton width="360px" />
          <UiSkeleton width="300px" />
        </div>
        <div class="repository-stats">
          <div v-for="stat in 3" :key="stat"><UiSkeleton width="70%" height="26px" /><UiSkeleton width="76%" /></div>
        </div>
      </section>
      <div class="detail-content">
        <section class="panel tags-panel tags-panel--skeleton">
          <div class="panel-head tag-panel-head"><div><UiSkeleton width="120px" height="22px" /><UiSkeleton width="310px" /></div><UiSkeleton variant="circle" width="28px" height="28px" /></div>
          <div v-for="row in 5" :key="row" class="tag-row-skeleton">
            <UiSkeleton width="70%" /><UiSkeleton width="64%" /><UiSkeleton width="58%" /><UiSkeleton width="76%" /><UiSkeleton width="76%" /><UiSkeleton width="44%" />
          </div>
        </section>
      </div>
    </template>

    <template v-else-if="detail">
      <header class="detail-header">
        <button class="back-link" @click="returnToDirectory">
          <el-icon><ArrowLeft /></el-icon> 返回镜像仓库
        </button>
        <el-button class="sync-button" :icon="Refresh" :loading="syncing" @click="syncTags">
          同步 Tag
        </el-button>
      </header>

      <section class="repository-hero">
        <div class="repository-title">
          <div class="breadcrumb">
            <span>{{ detail.registry.name }}</span>
            <i>/</i>
            <span class="breadcrumb-name">
              {{ detail.namespace.name }}
              <UiRemarkTooltip
                v-if="detail.namespace.remark"
                :content="detail.namespace.remark"
                placement="top"
              />
            </span>
          </div>
          <h1>{{ detail.repository.name }}</h1>
          <code>{{ detail.repository.full_name }}</code>
          <p v-if="detail.repository.remark" class="repository-remark">
            <Info :size="16" :stroke-width="1.5" />
            <span>{{ detail.repository.remark }}</span>
          </p>
        </div>
        <div class="repository-stats">
          <div><strong>{{ tags.length }}</strong><span>镜像 Tag</span></div>
          <div><strong>{{ detail.services.length }}</strong><span>关联服务</span></div>
          <div class="sync-time">
            <strong>{{ formatAbsoluteTime(detail.repository.last_synced_at) }}</strong>
            <span>最近同步</span>
          </div>
        </div>
      </section>

      <div class="detail-content">
        <section class="panel tags-panel">
          <div class="panel-head tag-panel-head">
            <div>
              <h2>镜像版本</h2>
              <p class="panel-description">浏览镜像构建信息，快捷复制可直接拉取的完整地址。</p>
            </div>
            <span class="count-badge">{{ tags.length }}</span>
          </div>
          <el-table
            :data="tagRows"
            :aria-busy="tagsInitialLoading || undefined"
            row-key="key"
            :span-method="tagSpanMethod"
            class="tag-table"
            empty-text="暂无 Tag，点击右上角同步"
          >
            <template #empty>
              <div v-if="tagsInitialLoading" class="tag-table-skeleton" aria-hidden="true">
                <div v-for="row in 5" :key="row" class="tag-row-skeleton">
                  <UiSkeleton width="70%" /><UiSkeleton width="64%" /><UiSkeleton width="58%" /><UiSkeleton width="76%" /><UiSkeleton width="76%" /><UiSkeleton width="44%" />
                </div>
              </div>
              <span v-else>暂无 Tag，点击右上角同步</span>
            </template>
            <el-table-column
              prop="tag"
              label="Tag"
              min-width="180"
              class-name="tag-cell"
            >
              <template #default="{ row }">
                <strong class="tag-name">{{ row.tag }}</strong>
              </template>
            </el-table-column>
            <el-table-column label="平台" min-width="140">
              <template #default="{ row }"><span class="platform-value">{{ row.platform }}</span></template>
            </el-table-column>
            <el-table-column label="大小" width="110">
              <template #default="{ row }">{{ formatSize(row.size_bytes) }}</template>
            </el-table-column>
            <el-table-column label="创建时间" min-width="180">
              <template #default="{ row }"><span class="time-value">{{ formatAbsoluteTime(row.created_at) }}</span></template>
            </el-table-column>
            <el-table-column label="修改时间" min-width="180">
              <template #default="{ row }"><span class="time-value">{{ formatAbsoluteTime(row.updated_at) }}</span></template>
            </el-table-column>
            <el-table-column label="操作" width="136" align="right" fixed="right">
              <template #default="{ row }">
                <el-button class="copy-button" :icon="CopyDocument" @click="copyImageAddress(row.tag)">
                  复制地址
                </el-button>
              </template>
            </el-table-column>
          </el-table>
          <footer v-if="tags.length" class="tag-pagination">
            <span class="pagination-summary">共 {{ tags.length }} 个 Tag</span>
            <div class="pagination-controls">
              <el-select
                v-model="pageSize"
                class="page-size-select"
                size="small"
                aria-label="每页显示数量"
                @change="changePageSize"
              >
                <el-option
                  v-for="size in pageSizeOptions"
                  :key="size"
                  :label="`${size} 条 / 页`"
                  :value="size"
                />
              </el-select>
              <el-pagination
                v-model:current-page="currentPage"
                :page-size="pageSize"
                :total="tags.length"
                layout="prev, pager, next"
                size="small"
              />
            </div>
          </footer>
        </section>

        <section class="panel services-panel">
          <div class="panel-head services-head">
            <div><h2>关联服务</h2><p class="panel-description">正在使用此镜像仓库的服务。</p></div>
            <span class="count-badge">{{ detail.services.length }}</span>
          </div>
          <div v-if="detail.services.length" class="service-list">
            <router-link
              v-for="service in detail.services"
              :key="service.id"
              class="service-item"
              :to="{ name: 'service-overview', params: { projectId: service.project_id, serviceId: service.id } }"
            >
              <span class="service-avatar">{{ service.name.slice(0, 1).toUpperCase() }}</span>
              <span><strong>{{ service.name }}</strong><small>{{ service.project_name }}</small></span>
              <span class="service-arrow">→</span>
            </router-link>
          </div>
          <div v-else class="services-empty">暂无关联服务</div>
        </section>
      </div>
    </template>
    </main>
  </div>
</template>

<style scoped>
.detail-shell { display: flex; height: 100%; min-height: 0; flex-direction: column; overflow: hidden; background: #f5f7fa; }
.detail-page { min-height: 0; flex: 1; box-sizing: border-box; padding: 24px 30px 48px; overflow-y: auto; scrollbar-gutter: stable; background: #f5f7fa; color: #27272a; }
.detail-header { display: flex; align-items: center; justify-content: space-between; width: min(1180px, 100%); margin: 0 auto 16px; }
.back-link { display: inline-flex; align-items: center; gap: 6px; padding: 0; border: 0; color: #52525b; background: none; font-size: 13px; cursor: pointer; }
.back-link:hover { color: #18181b; }
.sync-button { min-height: 32px; padding: 0 12px; color: #18181b; background: #fff; border-color: #e4e4e7; border-radius: 8px; box-shadow: 0 1px 2px rgb(0 0 0 / 4%); }
.sync-button:hover, .sync-button:focus { color: #18181b; background: #fafafa; border-color: #d4d4d8; }
.repository-hero { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 28px; width: min(1180px, 100%); box-sizing: border-box; margin: 0 auto 20px; padding: 24px; border: 1px solid #eaeaea; border-radius: 10px; background: #fff; box-shadow: 0 1px 2px rgb(0 0 0 / 2%); }
.repository-title { min-width: 0; }
.repository-title--skeleton { display: grid; gap: 10px; }
.repository-hero--skeleton .repository-stats > div { min-width: 110px; }
.breadcrumb { display: flex; align-items: center; gap: 7px; margin-bottom: 7px; color: #71717a; font-size: 12px; }
.breadcrumb i { color: #a1a1aa; font-style: normal; }
.breadcrumb-name { display: inline-flex; align-items: center; gap: 4px; }
h1 { margin: 0 0 9px; color: #18181b; font-size: 24px; font-weight: 600; line-height: 1.2; letter-spacing: -.025em; }
code { display: block; overflow: hidden; color: #52525b; font-family: var(--app-font-mono); font-size: 12px; text-overflow: ellipsis; white-space: nowrap; }
.repository-remark { display: flex; align-items: flex-start; gap: 6px; margin: 10px 0 0; color: #71717a; font-size: 13px; line-height: 1.5; }
.repository-remark > svg { flex: 0 0 auto; margin-top: 3px; color: #a1a1aa; }
.repository-stats { display: flex; align-items: stretch; }
.repository-stats > div { min-width: 86px; display: flex; flex-direction: column; justify-content: center; gap: 5px; padding: 3px 18px; }
.repository-stats > div + div { border-left: 1px solid #e4e4e7; }
.repository-stats strong { color: #18181b; font-size: 16px; font-weight: 600; line-height: 1; }
.repository-stats span { color: #71717a; font-size: 11px; }
.repository-stats .sync-time { min-width: 172px; }
.repository-stats .sync-time strong { font-size: 12px; font-weight: 500; }
.detail-content { width: min(1180px, 100%); display: grid; gap: 20px; margin: 0 auto; }
.panel { overflow: hidden; background: #fff; border: 1px solid #eaeaea; border-radius: 10px; box-shadow: 0 1px 2px rgb(0 0 0 / 2%); }
.panel-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 20px; padding: 24px; border-bottom: 1px solid #eaeaea; }
.tag-panel-head { min-height: auto; }
h2 { margin: 0; color: #18181b; font-size: 17px; font-weight: 600; line-height: 1.35; letter-spacing: -.01em; }
.panel-description { max-width: 720px; margin: 8px 0 0; color: #52525b; font-size: 13px; line-height: 1.6; }
.count-badge { min-width: 26px; height: 26px; display: grid; place-items: center; box-sizing: border-box; padding: 0 7px; color: #52525b; background: #f4f4f5; border: 1px solid #e4e4e7; border-radius: 999px; font-size: 12px; font-weight: 600; }
.tag-table { border: 0; }
.tags-panel--skeleton { overflow: hidden; }
.tags-panel--skeleton .tag-panel-head > div { display: grid; gap: 8px; }
.tag-table-skeleton { width: 100%; }
.tag-table :deep(.el-table__empty-text) { width: 100%; }
.tag-row-skeleton { display: grid; grid-template-columns: minmax(180px, 1fr) minmax(140px, .8fr) 110px minmax(180px, 1fr) minmax(180px, 1fr) 100px; gap: 20px; align-items: center; min-height: 52px; padding: 0 16px; box-sizing: border-box; border-bottom: 1px solid #eaeaea; }
.tag-row-skeleton:last-child { border-bottom: 0; }
:deep(.tag-table th.el-table__cell) { height: 42px; padding: 0; color: #71717a; background: #fafafa; font-size: 12px; font-weight: 500; }
:deep(.tag-table td.el-table__cell) { height: 52px; padding: 6px 0; color: #3f3f46; border-bottom-color: #eaeaea; font-size: 12px; }
:deep(.tag-table .cell) { padding: 0 16px; }
:deep(.tag-table .el-table__row:hover > td.el-table__cell) { background: #fafafa; }
.tag-name { display: block; overflow: hidden; color: #27272a; font-family: var(--app-font-mono); font-size: 12px; font-weight: 600; text-overflow: ellipsis; white-space: nowrap; }
.platform-value { color: #3f3f46; font-family: var(--app-font-mono); font-size: 12px; }
.time-value { color: #52525b; font-variant-numeric: tabular-nums; white-space: nowrap; }
.copy-button { min-height: 32px; padding: 0 12px; color: #18181b; background: #fff; border-color: #e4e4e7; border-radius: 8px; box-shadow: 0 1px 2px rgb(0 0 0 / 4%); font-size: 12px; font-weight: 500; }
.copy-button:hover, .copy-button:focus { color: #18181b; background: #fafafa; border-color: #d4d4d8; }
.tag-pagination { min-height: 56px; display: flex; align-items: center; justify-content: space-between; gap: 16px; box-sizing: border-box; padding: 10px 16px 10px 24px; background: #fafafa; border-top: 1px solid #eaeaea; }
.pagination-summary { color: #71717a; font-size: 12px; }
.pagination-controls { display: flex; align-items: center; gap: 12px; }
.page-size-select { width: 104px; }
:deep(.page-size-select .el-select__wrapper) { min-height: 32px; border-radius: 8px; box-shadow: 0 0 0 1px #e4e4e7 inset; }
:deep(.tag-pagination .el-pager li),
:deep(.tag-pagination .btn-prev),
:deep(.tag-pagination .btn-next) { min-width: 30px; height: 30px; margin: 0; color: #52525b; background: transparent; border-radius: 6px; transition: color .15s, background .15s; }
:deep(.tag-pagination .el-pagination) { gap: 4px; }
:deep(.tag-pagination .el-pager) { gap: 6px; margin: 0 4px; }
:deep(.tag-pagination .el-pager li:not(.is-active):hover),
:deep(.tag-pagination .el-pager li:not(.is-active):focus-visible),
:deep(.tag-pagination .btn-prev:hover:not(:disabled)),
:deep(.tag-pagination .btn-prev:focus-visible:not(:disabled)),
:deep(.tag-pagination .btn-next:hover:not(:disabled)),
:deep(.tag-pagination .btn-next:focus-visible:not(:disabled)) { color: #18181b; background: #e4e4e7; outline: none; }
:deep(.tag-pagination .el-pager li.is-active) { color: #fff; background: #18181b; }
.services-head { padding-top: 20px; padding-bottom: 20px; }
.service-list { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 12px; padding: 16px 24px 24px; }
.service-item { display: grid; grid-template-columns: 36px minmax(0, 1fr) auto; align-items: center; gap: 10px; padding: 11px 12px; color: inherit; background: #fff; border: 1px solid #e4e4e7; border-radius: 8px; box-shadow: 0 1px 2px rgb(0 0 0 / 2%); text-decoration: none; transition: border-color .15s, background .15s; }
.service-item:hover { border-color: #d4d4d8; background: #fafafa; }
.service-avatar { width: 36px; height: 36px; display: grid; place-items: center; color: #3f3f46; background: #f4f4f5; border-radius: 8px; font-weight: 600; }
.service-item > span:nth-child(2) { min-width: 0; display: grid; gap: 3px; }
.service-item strong, .service-item small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.service-item strong { color: #27272a; font-size: 13px; }
.service-item small { color: #71717a; font-size: 11px; }
.service-arrow { color: #a1a1aa; }
.services-empty { padding: 22px; color: #71717a; font-size: 12px; text-align: center; }
@media (max-width: 1000px) {
  .repository-hero { grid-template-columns: minmax(0, 1fr); }
  .repository-stats { justify-self: stretch; }
  .repository-stats > div { flex: 1; }
}
@media (max-width: 640px) {
  .detail-page { padding: 18px 12px; }
  .repository-hero { padding: 20px; }
  .repository-stats { overflow-x: auto; }
  .repository-stats > div { min-width: 85px; padding: 10px 12px; }
  .repository-stats .sync-time { min-width: 170px; }
  .panel-head { padding: 20px; }
  .panel-description { max-width: 260px; }
  .service-list { padding: 12px 20px 20px; }
  .tag-pagination { align-items: flex-start; flex-direction: column; padding: 12px 20px; }
  .pagination-controls { width: 100%; justify-content: space-between; }
}
</style>
