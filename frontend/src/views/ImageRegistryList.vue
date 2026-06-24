<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Delete, Plus, Refresh } from '@element-plus/icons-vue'
import {
  createImageRegistry,
  createImageRepository,
  deleteImageRegistry,
  deleteImageRepository,
  fetchImageRegistries,
  fetchImageRepositories,
  fetchImageTags,
  syncImageTags,
  type ImageRegistry,
  type ImageRepository,
  type ImageTag,
} from '@/api/imageRegistries'

const registries = ref<ImageRegistry[]>([])
const repositories = ref<ImageRepository[]>([])
const selectedRepositoryId = ref('')
const tags = ref<ImageTag[]>([])
const loading = ref(false)
const syncing = ref(false)
const registryDialogVisible = ref(false)
const repositoryDialogVisible = ref(false)
const registryForm = reactive({ name: '', registry_url: '', username: '', password: '' })
const repositoryForm = reactive({ registry_id: '', namespace: '', name: '' })

const selectedRepository = computed(
  () => repositories.value.find(item => item.id === selectedRepositoryId.value) ?? null,
)
const tagRows = computed(() =>
  tags.value.flatMap(tag => {
    const platforms = tag.platforms.length
      ? tag.platforms
      : [{ digest: '', platform: '-', size_bytes: 0, created_at: null }]
    return platforms.map(platform => ({
      key: `${tag.id}:${platform.platform}:${platform.digest}`,
      tag: tag.tag,
      synced_at: tag.synced_at,
      ...platform,
    }))
  }),
)

function errorMessage(error: any, fallback: string) {
  return error?.response?.data?.detail || error?.message || fallback
}

async function loadTags() {
  tags.value = selectedRepositoryId.value
    ? await fetchImageTags(selectedRepositoryId.value)
    : []
}

async function loadAll() {
  loading.value = true
  try {
    ;[registries.value, repositories.value] = await Promise.all([
      fetchImageRegistries(),
      fetchImageRepositories(),
    ])
    if (!repositories.value.some(item => item.id === selectedRepositoryId.value)) {
      selectedRepositoryId.value = repositories.value[0]?.id ?? ''
    }
    await loadTags()
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载镜像仓库失败'))
  } finally {
    loading.value = false
  }
}

async function submitRegistry() {
  try {
    await createImageRegistry({
      ...registryForm,
      registry_type: 'aliyun_acr',
      auth_config: {},
    })
    registryDialogVisible.value = false
    Object.assign(registryForm, { name: '', registry_url: '', username: '', password: '' })
    await loadAll()
    ElMessage.success('镜像源已创建')
  } catch (error) {
    ElMessage.error(errorMessage(error, '创建镜像源失败'))
  }
}

async function submitRepository() {
  try {
    const created = await createImageRepository(repositoryForm)
    repositoryDialogVisible.value = false
    Object.assign(repositoryForm, { registry_id: '', namespace: '', name: '' })
    await loadAll()
    selectedRepositoryId.value = created.id
    await loadTags()
    ElMessage.success('仓库已创建')
  } catch (error) {
    ElMessage.error(errorMessage(error, '创建仓库失败'))
  }
}

async function removeRegistry(id: string) {
  await deleteImageRegistry(id)
  await loadAll()
}

async function removeRepository(id: string) {
  await deleteImageRepository(id)
  await loadAll()
}

async function syncTags() {
  if (!selectedRepositoryId.value) return
  syncing.value = true
  try {
    tags.value = await syncImageTags(selectedRepositoryId.value)
    await loadAll()
    ElMessage.success('Tag 已同步')
  } catch (error) {
    ElMessage.error(errorMessage(error, '同步 Tag 失败'))
  } finally {
    syncing.value = false
  }
}

function formatSize(bytes: number) {
  if (!bytes) return '-'
  return `${(bytes / 1024 / 1024).toFixed(2)}MB`
}

function formatTime(value?: string | null) {
  return value ? new Date(value).toLocaleString() : '-'
}

watch(selectedRepositoryId, loadTags)
onMounted(loadAll)
</script>

<template>
  <main class="registry-page">
    <header class="page-header">
      <div>
        <h1>镜像仓库</h1>
        <p>按镜像源、命名空间和仓库管理可用于项目的镜像。</p>
      </div>
      <el-button :icon="Refresh" :loading="loading" @click="loadAll">刷新</el-button>
    </header>

    <div class="workspace">
      <section class="catalog">
        <div class="section-head">
          <h2>仓库目录</h2>
          <div>
            <el-button size="small" :icon="Plus" @click="registryDialogVisible = true">镜像源</el-button>
            <el-button type="primary" size="small" :icon="Plus" :disabled="!registries.length" @click="repositoryDialogVisible = true">仓库</el-button>
          </div>
        </div>
        <div v-loading="loading" class="catalog-list">
          <div v-for="registry in registries" :key="registry.id" class="registry-group">
            <div class="registry-row">
              <div>
                <strong>{{ registry.name }}</strong>
                <span>{{ registry.registry_url }}</span>
              </div>
              <el-popconfirm title="删除该镜像源及全部仓库？" @confirm="removeRegistry(registry.id)">
                <template #reference><el-button text :icon="Delete" /></template>
              </el-popconfirm>
            </div>
            <button
              v-for="repository in repositories.filter(item => item.registry_id === registry.id)"
              :key="repository.id"
              :class="['repository-row', { active: repository.id === selectedRepositoryId }]"
              @click="selectedRepositoryId = repository.id"
            >
              <span>{{ repository.namespace }} / {{ repository.name }}</span>
              <el-popconfirm title="删除该仓库？" @confirm.stop="removeRepository(repository.id)">
                <template #reference><el-button text :icon="Delete" @click.stop /></template>
              </el-popconfirm>
            </button>
          </div>
          <el-empty v-if="!loading && !registries.length" description="暂无镜像源" />
        </div>
      </section>

      <section class="tags-panel">
        <div class="section-head">
          <div>
            <h2>镜像 Tag</h2>
            <span class="repository-name">{{ selectedRepository?.full_name || '请选择仓库' }}</span>
          </div>
          <el-button type="primary" :icon="Refresh" :loading="syncing" :disabled="!selectedRepository" @click="syncTags">同步</el-button>
        </div>
        <el-table :data="tagRows" row-key="key" v-loading="loading" stripe border height="100%">
          <el-table-column prop="tag" label="Tag" min-width="160" />
          <el-table-column label="大小" width="120">
            <template #default="{ row }">{{ formatSize(row.size_bytes) }}</template>
          </el-table-column>
          <el-table-column prop="platform" label="平台" width="150" />
          <el-table-column label="构建时间" min-width="190">
            <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
          </el-table-column>
          <el-table-column label="同步时间" min-width="190">
            <template #default="{ row }">{{ formatTime(row.synced_at) }}</template>
          </el-table-column>
        </el-table>
      </section>
    </div>

    <el-dialog v-model="registryDialogVisible" title="新增镜像源" width="480px">
      <el-form label-position="top">
        <el-form-item label="名称"><el-input v-model="registryForm.name" /></el-form-item>
        <el-form-item label="Registry 地址"><el-input v-model="registryForm.registry_url" placeholder="crpi.example.com" /></el-form-item>
        <el-form-item label="用户名"><el-input v-model="registryForm.username" /></el-form-item>
        <el-form-item label="密码"><el-input v-model="registryForm.password" type="password" show-password /></el-form-item>
      </el-form>
      <template #footer><el-button @click="registryDialogVisible = false">取消</el-button><el-button type="primary" @click="submitRegistry">创建</el-button></template>
    </el-dialog>

    <el-dialog v-model="repositoryDialogVisible" title="新增仓库" width="480px">
      <el-form label-position="top">
        <el-form-item label="镜像源">
          <el-select v-model="repositoryForm.registry_id" style="width: 100%">
            <el-option v-for="item in registries" :key="item.id" :label="item.name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="命名空间"><el-input v-model="repositoryForm.namespace" /></el-form-item>
        <el-form-item label="仓库"><el-input v-model="repositoryForm.name" /></el-form-item>
      </el-form>
      <template #footer><el-button @click="repositoryDialogVisible = false">取消</el-button><el-button type="primary" @click="submitRepository">创建</el-button></template>
    </el-dialog>
  </main>
</template>

<style scoped>
.registry-page { min-height: 100%; padding: 24px; background: #f6f8fb; color: #1f2937; }
.page-header, .section-head, .registry-row, .repository-row { display: flex; align-items: center; justify-content: space-between; }
.page-header { margin-bottom: 20px; }
h1 { margin: 0 0 6px; font-size: 24px; }
h2 { margin: 0; font-size: 16px; }
p, .repository-name, .registry-row span { margin: 0; color: #64748b; font-size: 13px; }
.workspace { display: grid; grid-template-columns: minmax(300px, 34%) minmax(0, 1fr); gap: 16px; height: calc(100vh - 130px); }
.catalog, .tags-panel { min-height: 0; padding: 16px; background: #fff; border: 1px solid #e2e8f0; border-radius: 8px; }
.catalog-list { margin-top: 14px; height: calc(100% - 48px); overflow: auto; }
.registry-group { border-top: 1px solid #e5e7eb; padding: 12px 0; }
.registry-row > div { display: grid; gap: 3px; min-width: 0; }
.repository-row { width: 100%; min-height: 40px; margin-top: 4px; padding: 5px 8px 5px 18px; border: 0; border-radius: 6px; background: transparent; cursor: pointer; color: #334155; text-align: left; }
.repository-row:hover, .repository-row.active { background: #eff6ff; color: #1d4ed8; }
.tags-panel { display: flex; flex-direction: column; }
.tags-panel .section-head { margin-bottom: 14px; }
@media (max-width: 900px) { .workspace { grid-template-columns: 1fr; height: auto; } .catalog, .tags-panel { min-height: 420px; } }
@media (max-width: 640px) {
  .registry-page { padding: 16px 12px; }
  .page-header { align-items: flex-start; gap: 12px; }
  .section-head { align-items: flex-start; gap: 10px; }
  .section-head > div:last-child { display: flex; flex-wrap: wrap; justify-content: flex-end; }
}
</style>
