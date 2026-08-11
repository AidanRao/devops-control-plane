<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowDown,
  Check,
  Plus,
  Search,
} from '@element-plus/icons-vue'
import {
  createImageNamespace,
  createImageRegistry,
  createImageRepository,
  deleteImageNamespace,
  fetchImageRegistryCatalog,
  updateImageNamespace,
  updateImageRegistry,
  updateImageRepository,
  type ImageNamespace,
  type ImageRegistry,
  type ImageRegistryCatalogItem,
  type ImageRepository,
} from '@/entities/image-registry'
import {
  filterNamespaceRows,
  filterRepositoryRows,
  flattenRepositories,
  healthStatusClass,
  healthStatusLabel,
  namespaceCredentialLabels,
  namespaceOptions,
  repositoryCount,
  registryTypeLabel,
  resolveSelectedRegistryId,
} from '@/features/image-registries/manage/model/registryWorkspace'
import {
  deleteRepositoryWithOptionalRemote,
  ensureRemoteRepositoryForCreate,
  syncRemoteNamespaceRepositories,
} from '@/features/image-registries/manage/model/registryRemoteActions'
import {
  UiConfirmDialog,
  UiFormField,
  UiInput,
  UiMenu,
  UiMenuItem,
  UiModal,
  UiRemarkTooltip,
  UiSelect,
  UiSheet,
  UiSkeleton,
} from '@/shared/ui'
import { confirm, notify } from '@/shared/lib/uiFeedback'

const router = useRouter()
const catalog = ref<ImageRegistryCatalogItem[]>([])
const loading = ref(false)
const loaded = ref(false)
const initialLoading = computed(() => !loaded.value)
const saving = ref(false)
const selectedRegistryId = ref('')
const activeTab = ref<'repositories' | 'namespaces'>('repositories')
const repositoryQuery = ref('')
const namespaceFilterId = ref('')
const namespaceQuery = ref('')

const registryDialogVisible = ref(false)
const namespaceDialogVisible = ref(false)
const repositoryDialogVisible = ref(false)
const repositoryDeleteDialogVisible = ref(false)
const editingRegistryId = ref('')
const editingNamespaceId = ref('')
const editingRepositoryId = ref('')
const repositoryPendingDelete = ref<ImageRepository | null>(null)
const deleteRemoteRepositoryToo = ref(false)
const registryInitial = ref('')
const namespaceInitial = ref('')
const repositoryInitial = ref('')

const registryForm = reactive({
  name: '',
  registry_type: 'aliyun_acr',
  registry_url: '',
})
const namespaceForm = reactive({
  registry_id: '',
  name: '',
  username: '',
  password: '',
  api_client_id: '',
  api_client_secret: '',
  remark: '',
})
const repositoryForm = reactive({
  namespace_id: '',
  name: '',
  remark: '',
})

const selectedRegistry = computed(() =>
  catalog.value.find(item => item.id === selectedRegistryId.value),
)
const selectedRegistryType = computed(() =>
  selectedRegistry.value?.registry_type ?? 'aliyun_acr',
)
const credentialLabels = computed(() =>
  namespaceCredentialLabels(selectedRegistryType.value),
)
const selectedRepositoryCount = computed(() =>
  selectedRegistry.value ? repositoryCount(selectedRegistry.value) : 0,
)
const selectedRepositories = computed(() =>
  selectedRegistry.value ? flattenRepositories(selectedRegistry.value) : [],
)
const selectedNamespaceOptions = computed(() =>
  selectedRegistry.value ? namespaceOptions(selectedRegistry.value) : [],
)
const filteredRepositories = computed(() =>
  filterRepositoryRows(
    selectedRepositories.value,
    repositoryQuery.value,
    namespaceFilterId.value,
  ),
)
const filteredNamespaces = computed(() =>
  selectedRegistry.value
    ? filterNamespaceRows(selectedRegistry.value.namespaces, namespaceQuery.value)
    : [],
)
const registryDirty = computed(() => JSON.stringify(registryForm) !== registryInitial.value)
const namespaceDirty = computed(() => JSON.stringify(namespaceForm) !== namespaceInitial.value)
const repositoryDirty = computed(() => JSON.stringify(repositoryForm) !== repositoryInitial.value)

watch(selectedRegistryId, () => {
  repositoryQuery.value = ''
  namespaceFilterId.value = ''
  namespaceQuery.value = ''
})

function errorMessage(error: any, fallback: string) {
  const detail = error?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (detail?.message) return detail.message
  return error?.message || fallback
}

async function loadCatalog(preferredRegistryId = selectedRegistryId.value) {
  loading.value = true
  try {
    catalog.value = await fetchImageRegistryCatalog()
    selectedRegistryId.value = resolveSelectedRegistryId(
      catalog.value,
      preferredRegistryId,
    )
  } catch (error) {
    notify.error(errorMessage(error, '加载镜像仓库失败'))
  } finally {
    loading.value = false
    loaded.value = true
  }
}

function handleRegistryCommand(command: string) {
  if (command === 'create') {
    openRegistryDialog()
    return
  }
  selectedRegistryId.value = command.replace('select:', '')
}

function openRepositoryDetail(repositoryId: string) {
  router.push({
    name: 'image-repository-detail',
    params: { repositoryId },
  })
}

function openRegistryDialog(registry?: ImageRegistry) {
  editingRegistryId.value = registry?.id ?? ''
  Object.assign(registryForm, {
    name: registry?.name ?? '',
    registry_type: registry?.registry_type ?? 'aliyun_acr',
    registry_url: registry?.registry_url ?? '',
  })
  registryInitial.value = JSON.stringify(registryForm)
  registryDialogVisible.value = true
}

function openNamespaceDialog(namespace?: ImageNamespace) {
  const registryId = namespace?.registry_id ?? selectedRegistryId.value
  if (!registryId) return

  editingNamespaceId.value = namespace?.id ?? ''
  Object.assign(namespaceForm, {
    registry_id: registryId,
    name: namespace?.name ?? '',
    username: namespace?.username ?? '',
    password: '',
    api_client_id: namespace?.api_client_id ?? '',
    api_client_secret: '',
    remark: namespace?.remark ?? '',
  })
  namespaceInitial.value = JSON.stringify(namespaceForm)
  namespaceDialogVisible.value = true
}

function openRepositoryDialog(repository?: ImageRepository) {
  if (!selectedRegistry.value?.namespaces.length) {
    activeTab.value = 'namespaces'
    notify.warning('请先创建命名空间')
    return
  }

  editingRepositoryId.value = repository?.id ?? ''
  Object.assign(repositoryForm, {
    namespace_id: repository?.namespace_id
      || namespaceFilterId.value
      || selectedRegistry.value.namespaces[0].id,
    name: repository?.name ?? '',
    remark: repository?.remark ?? '',
  })
  repositoryInitial.value = JSON.stringify(repositoryForm)
  repositoryDialogVisible.value = true
}

async function submitRegistry() {
  saving.value = true
  try {
    const payload = { ...registryForm, auth_config: {} }
    let preferredRegistryId = selectedRegistryId.value
    if (editingRegistryId.value) {
      await updateImageRegistry(editingRegistryId.value, payload)
    } else {
      const created = await createImageRegistry(payload)
      preferredRegistryId = created.id
    }
    registryDialogVisible.value = false
    await loadCatalog(preferredRegistryId)
    notify.success(editingRegistryId.value ? '镜像源已更新' : '镜像源已创建')
  } catch (error) {
    notify.error(errorMessage(error, '保存镜像源失败'))
  } finally {
    saving.value = false
  }
}

async function submitNamespace() {
  saving.value = true
  try {
    if (editingNamespaceId.value) {
      await updateImageNamespace(editingNamespaceId.value, namespaceForm)
    } else {
      await createImageNamespace(namespaceForm)
    }
    namespaceDialogVisible.value = false
    await loadCatalog()
    notify.success(editingNamespaceId.value ? '命名空间已更新' : '命名空间已创建')
  } catch (error) {
    notify.error(errorMessage(error, '保存命名空间失败'))
  } finally {
    saving.value = false
  }
}

async function submitRepository() {
  saving.value = true
  try {
    const payload = { ...repositoryForm }
    if (!editingRepositoryId.value) {
      await ensureRemoteRepositoryForCreate(selectedRegistryType.value, payload)
    }

    if (editingRepositoryId.value) {
      await updateImageRepository(editingRepositoryId.value, payload)
    } else {
      await createImageRepository(payload)
    }
    repositoryDialogVisible.value = false
    await loadCatalog()
    notify.success(editingRepositoryId.value ? '仓库已更新' : '仓库已创建')
  } catch (error: any) {
    if (error === 'cancel' || error === 'close') return
    notify.error(errorMessage(error, '保存仓库失败'))
  } finally {
    saving.value = false
  }
}

async function removeNamespace(namespace: ImageNamespace) {
  const confirmed = await confirm({
    title: `删除命名空间“${namespace.name}”？`,
    description: '删除命名空间可能影响关联仓库，且无法撤销。',
    confirmText: '删除命名空间',
    tone: 'danger',
  })
  if (!confirmed) return
  try {
    await deleteImageNamespace(namespace.id)
    await loadCatalog()
    notify.success('命名空间已删除')
  } catch (error: any) {
    notify.error(errorMessage(error, '删除命名空间失败'))
  }
}

function removeRepository(repository: ImageRepository) {
  repositoryPendingDelete.value = repository
  deleteRemoteRepositoryToo.value = false
  repositoryDeleteDialogVisible.value = true
}

async function confirmRepositoryDelete() {
  const repository = repositoryPendingDelete.value
  if (!repository) return
  saving.value = true
  try {
    await deleteRepositoryWithOptionalRemote(
      repository,
      deleteRemoteRepositoryToo.value,
    )
    repositoryDeleteDialogVisible.value = false
    repositoryPendingDelete.value = null
    await loadCatalog()
    notify.success('仓库已删除')
  } catch (error) {
    notify.error(errorMessage(error, '删除仓库失败'))
  } finally {
    saving.value = false
  }
}

async function syncNamespace(namespace: ImageNamespace) {
  saving.value = true
  try {
    const result = await syncRemoteNamespaceRepositories(namespace)
    await loadCatalog()
    notify.success(`已同步 ${result.created_count} 个远端仓库`)
  } catch (error) {
    notify.error(errorMessage(error, '同步远端仓库失败'))
  } finally {
    saving.value = false
  }
}

async function copyRepositoryAddress(repository: ImageRepository) {
  try {
    await navigator.clipboard.writeText(repository.full_name)
    notify.success('镜像地址已复制')
  } catch {
    notify.error('复制镜像地址失败')
  }
}

onMounted(() => loadCatalog())
</script>

<template>
  <main class="registry-page">
    <header class="page-header">
      <div>
        <p class="eyebrow">CONTAINER REGISTRY</p>
        <h1>镜像仓库</h1>
      </div>

      <el-dropdown
        v-if="selectedRegistry"
        trigger="click"
        @command="handleRegistryCommand"
      >
        <button class="registry-switcher">
          <span class="registry-dot" />
          <span class="registry-switcher-name">{{ selectedRegistry.name }}</span>
          <el-icon><ArrowDown /></el-icon>
        </button>
        <template #dropdown>
          <el-dropdown-menu class="registry-dropdown">
            <el-dropdown-item
              v-for="registry in catalog"
              :key="registry.id"
              :command="`select:${registry.id}`"
              :class="{ 'is-selected-registry': registry.id === selectedRegistryId }"
            >
              <el-icon class="selection-icon">
                <Check v-if="registry.id === selectedRegistryId" />
              </el-icon>
              <span>{{ registry.name }}</span>
            </el-dropdown-item>
            <el-dropdown-item divided command="create">
              <el-icon><Plus /></el-icon>
              新增镜像源
            </el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
      <UiSkeleton v-else-if="initialLoading" variant="rect" width="164px" height="36px" />
    </header>

    <template v-if="initialLoading">
      <section class="registry-overview registry-overview--skeleton" aria-hidden="true">
        <div class="registry-identity"><div><UiSkeleton width="160px" height="22px" /><UiSkeleton width="110px" /></div><UiSkeleton width="280px" /></div>
        <div v-for="metric in 2" :key="metric" class="overview-metric"><UiSkeleton width="68px" /><UiSkeleton width="42px" height="28px" /></div>
        <UiSkeleton variant="rect" width="68px" height="36px" />
      </section>
      <section class="workspace-card registry-workspace-skeleton" aria-busy="true" aria-label="正在加载镜像仓库">
        <div class="registry-workspace-skeleton__tabs"><UiSkeleton width="96px" height="22px" /><UiSkeleton width="88px" height="22px" /></div>
        <div class="tab-toolbar repository-toolbar"><UiSkeleton variant="rect" height="36px" /><UiSkeleton variant="rect" height="36px" /><UiSkeleton variant="rect" width="132px" height="36px" /></div>
        <div v-for="row in 5" :key="row" class="registry-workspace-skeleton__row" aria-hidden="true">
          <UiSkeleton :width="row % 2 ? '70%' : '82%'" /><UiSkeleton width="68%" /><UiSkeleton width="84%" /><UiSkeleton variant="rect" width="68px" height="24px" /><UiSkeleton width="72%" />
        </div>
      </section>
    </template>

    <template v-else-if="selectedRegistry">
      <section class="registry-overview">
        <div class="registry-identity">
          <div>
            <strong>{{ selectedRegistry.name }}</strong>
            <span>{{ registryTypeLabel(selectedRegistry.registry_type) }}</span>
          </div>
          <code>{{ selectedRegistry.registry_url }}</code>
        </div>
        <div class="overview-metric">
          <span>命名空间</span>
          <strong>{{ selectedRegistry.namespaces.length }}</strong>
        </div>
        <div class="overview-metric">
          <span>镜像仓库</span>
          <strong>{{ selectedRepositoryCount }}</strong>
        </div>
        <el-button @click="openRegistryDialog(selectedRegistry)">编辑</el-button>
      </section>

      <section class="workspace-card">
        <el-tabs v-model="activeTab">
          <el-tab-pane name="repositories">
            <template #label>
              <span class="tab-label">
                镜像仓库
                <em>{{ selectedRepositoryCount }}</em>
              </span>
            </template>

            <div class="tab-toolbar repository-toolbar">
              <el-input
                v-model="repositoryQuery"
                :prefix-icon="Search"
                clearable
                placeholder="输入仓库名筛选"
              />
              <el-select
                v-model="namespaceFilterId"
                clearable
                placeholder="全部命名空间"
              >
                <el-option
                  v-for="option in selectedNamespaceOptions"
                  :key="option.value"
                  :label="option.label"
                  :value="option.value"
                />
              </el-select>
              <el-button type="primary" :icon="Plus" @click="openRepositoryDialog()">
                新增镜像仓库
              </el-button>
            </div>

            <el-table
              v-if="filteredRepositories.length"
              :data="filteredRepositories"
              row-key="id"
            >
              <el-table-column prop="name" label="仓库名称" min-width="180">
                <template #default="{ row }">
                  <span class="repository-name-cell">
                    <button
                      class="repository-name"
                      @click="openRepositoryDetail(row.id)"
                    >
                      {{ row.name }}
                    </button>
                    <UiRemarkTooltip
                      v-if="row.remark"
                      :content="row.remark"
                      placement="top"
                    />
                  </span>
                </template>
              </el-table-column>
              <el-table-column
                prop="namespace_name"
                label="命名空间"
                min-width="150"
              />
              <el-table-column prop="full_name" label="镜像地址" min-width="360">
                <template #default="{ row }">
                  <code class="repository-address">{{ row.full_name }}</code>
                </template>
              </el-table-column>
              <el-table-column label="状态" width="110">
                <template #default="{ row }">
                  <span :class="['health-status', healthStatusClass(row.health_status)]">
                    <el-icon
                      v-if="row.health_status === 'ok'"
                      class="health-status-icon"
                    >
                      <Check />
                    </el-icon>
                    {{ healthStatusLabel(row.health_status) }}
                  </span>
                </template>
              </el-table-column>
              <el-table-column label="操作" min-width="230" fixed="right">
                <template #default="{ row }">
                  <div class="table-actions">
                    <el-button link type="primary" @click="openRepositoryDetail(row.id)">
                      查看
                    </el-button>
                    <el-button link type="primary" @click="openRepositoryDialog(row)">
                      编辑
                    </el-button>
                    <el-button link type="primary" @click="copyRepositoryAddress(row)">
                      复制地址
                    </el-button>
                    <UiMenu>
                      <UiMenuItem danger @select="removeRepository(row)">
                        删除
                      </UiMenuItem>
                    </UiMenu>
                  </div>
                </template>
              </el-table-column>
            </el-table>

            <el-empty
              v-else
              :description="selectedRepositories.length
                ? '没有匹配的镜像仓库'
                : '暂无镜像仓库'"
            >
              <el-button
                v-if="!selectedRepositories.length"
                type="primary"
                @click="openRepositoryDialog()"
              >
                新增镜像仓库
              </el-button>
            </el-empty>
          </el-tab-pane>

          <el-tab-pane name="namespaces">
            <template #label>
              <span class="tab-label">
                命名空间
                <em>{{ selectedRegistry.namespaces.length }}</em>
              </span>
            </template>

            <div class="tab-toolbar namespace-toolbar">
              <el-input
                v-model="namespaceQuery"
                :prefix-icon="Search"
                clearable
                placeholder="输入命名空间筛选"
              />
              <el-button type="primary" :icon="Plus" @click="openNamespaceDialog()">
                新增命名空间
              </el-button>
            </div>

            <el-table
              v-if="filteredNamespaces.length"
              :data="filteredNamespaces"
              row-key="id"
            >
              <el-table-column prop="name" label="命名空间" min-width="220">
                <template #default="{ row }">
                  <span class="namespace-name-cell">
                    {{ row.name }}
                    <UiRemarkTooltip
                      v-if="row.remark"
                      :content="row.remark"
                      placement="top"
                    />
                  </span>
                </template>
              </el-table-column>
              <el-table-column prop="repository_count" label="仓库数" width="110" />
              <el-table-column label="状态" width="110">
                <template #default="{ row }">
                  <span :class="['health-status', healthStatusClass(row.health_status)]">
                    <el-icon
                      v-if="row.health_status === 'ok'"
                      class="health-status-icon"
                    >
                      <Check />
                    </el-icon>
                    {{ healthStatusLabel(row.health_status) }}
                  </span>
                </template>
              </el-table-column>
              <el-table-column label="操作" min-width="160" fixed="right">
                <template #default="{ row }">
                  <div class="table-actions">
                    <el-button
                      v-if="selectedRegistryType === 'tencent_tcr_personal'"
                      link
                      type="primary"
                      @click="syncNamespace(row)"
                    >
                      同步远端仓库
                    </el-button>
                    <el-button link type="primary" @click="openNamespaceDialog(row)">
                      编辑
                    </el-button>
                    <UiMenu>
                      <UiMenuItem
                        danger
                        :disabled="row.repository_count > 0"
                        @select="removeNamespace(row)"
                      >
                        <el-tooltip
                          :disabled="row.repository_count === 0"
                          content="命名空间下存在仓库，无法删除"
                          placement="left"
                        >
                          <span class="disabled-menu-label">删除</span>
                        </el-tooltip>
                      </UiMenuItem>
                    </UiMenu>
                  </div>
                </template>
              </el-table-column>
            </el-table>

            <el-empty
              v-else
              :description="selectedRegistry.namespaces.length
                ? '没有匹配的命名空间'
                : '暂无命名空间'"
            >
              <el-button
                v-if="!selectedRegistry.namespaces.length"
                type="primary"
                @click="openNamespaceDialog()"
              >
                新增命名空间
              </el-button>
            </el-empty>
          </el-tab-pane>
        </el-tabs>
      </section>
    </template>

    <section v-else class="empty-catalog-card">
      <el-empty description="暂无镜像源">
        <el-button type="primary" @click="openRegistryDialog()">
          新增镜像源
        </el-button>
      </el-empty>
    </section>

    <component
      :is="editingRegistryId ? UiSheet : UiModal"
      v-model:open="registryDialogVisible"
      :title="editingRegistryId ? '编辑镜像源' : '新增镜像源'"
      :busy="saving"
      :dirty="registryDirty"
      confirm-text="保存镜像源"
      @confirm="submitRegistry"
    >
      <div class="registry-overlay-form">
        <UiFormField label="名称" required>
          <UiInput v-model="registryForm.name" />
        </UiFormField>
        <UiFormField label="类型" required>
          <UiSelect
            v-model="registryForm.registry_type"
            :options="[
              { label: '阿里云 ACR', value: 'aliyun_acr' },
              { label: '腾讯云 TCR 个人版', value: 'tencent_tcr_personal' },
            ]"
          />
        </UiFormField>
        <UiFormField label="Registry 地址" required>
          <UiInput
            v-model="registryForm.registry_url"
            placeholder="crpi.example.com"
          />
        </UiFormField>
      </div>
    </component>

    <component
      :is="editingNamespaceId ? UiSheet : UiModal"
      v-model:open="namespaceDialogVisible"
      :title="editingNamespaceId ? '编辑命名空间' : '新增命名空间'"
      :busy="saving"
      :dirty="namespaceDirty"
      confirm-text="保存命名空间"
      @confirm="submitNamespace"
    >
      <div class="registry-overlay-form">
        <UiFormField label="镜像源">
          <UiInput :model-value="selectedRegistry?.name" disabled />
        </UiFormField>
        <UiFormField label="命名空间" required>
          <UiInput v-model="namespaceForm.name" />
        </UiFormField>
        <template v-if="selectedRegistryType === 'tencent_tcr_personal'">
          <div class="credential-group-title">腾讯云 API</div>
          <UiFormField :label="credentialLabels.apiClientId">
            <UiInput v-model="namespaceForm.api_client_id" />
          </UiFormField>
          <UiFormField
            :label="editingNamespaceId
              ? credentialLabels.apiClientSecretEditing
              : credentialLabels.apiClientSecret"
          >
            <UiInput
              v-model="namespaceForm.api_client_secret"
              type="password"
              show-password
            />
          </UiFormField>
          <div class="credential-group-title">Docker Registry</div>
        </template>
        <UiFormField :label="credentialLabels.username">
          <UiInput v-model="namespaceForm.username" />
        </UiFormField>
        <UiFormField
          :label="editingNamespaceId
            ? credentialLabels.passwordEditing
            : credentialLabels.password"
        >
          <UiInput
            v-model="namespaceForm.password"
            type="password"
            show-password
          />
        </UiFormField>
        <UiFormField label="备注">
          <UiInput
            v-model="namespaceForm.remark"
            type="textarea"
            :maxlength="100"
            show-word-limit
            :autosize="{ minRows: 2, maxRows: 4 }"
            placeholder="可选，不超过 100 字"
          />
        </UiFormField>
      </div>
    </component>

    <component
      :is="editingRepositoryId ? UiSheet : UiModal"
      v-model:open="repositoryDialogVisible"
      :title="editingRepositoryId ? '编辑仓库' : '新增仓库'"
      :busy="saving"
      :dirty="repositoryDirty"
      confirm-text="保存仓库"
      @confirm="submitRepository"
    >
      <div class="registry-overlay-form">
        <UiFormField label="命名空间" required>
          <UiSelect
            v-model="repositoryForm.namespace_id"
            filterable
            :disabled="Boolean(editingRepositoryId)"
            :options="selectedNamespaceOptions"
          />
        </UiFormField>
        <UiFormField label="仓库名称" required>
          <UiInput v-model="repositoryForm.name" />
        </UiFormField>
        <UiFormField label="备注">
          <UiInput
            v-model="repositoryForm.remark"
            type="textarea"
            :maxlength="100"
            show-word-limit
            :autosize="{ minRows: 2, maxRows: 4 }"
            placeholder="可选，不超过 100 字"
          />
        </UiFormField>
      </div>
    </component>

    <UiConfirmDialog
      v-model:open="repositoryDeleteDialogVisible"
      title="删除仓库"
      :description="`确认删除本地仓库“${repositoryPendingDelete?.name || ''}”？`"
      confirm-text="删除仓库"
      tone="danger"
      :busy="saving"
      @confirm="confirmRepositoryDelete"
    >
      <p class="danger-copy">
        确认删除本地仓库「{{ repositoryPendingDelete?.name }}」？
      </p>
      <el-checkbox
        v-if="selectedRegistryType === 'tencent_tcr_personal'"
        v-model="deleteRemoteRepositoryToo"
      >
        同时删除腾讯云远端仓库及其中镜像数据
      </el-checkbox>
      <p
        v-if="selectedRegistryType === 'tencent_tcr_personal' && deleteRemoteRepositoryToo"
        class="danger-copy strong"
      >
        远端删除是高危操作，会删除腾讯云仓库及镜像数据，操作不可逆。
      </p>
    </UiConfirmDialog>
  </main>
</template>

<style scoped>
.registry-page {
  min-height: 100%;
  padding: 28px;
  background: #f4f7fb;
  color: #172033;
}

.page-header {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 24px;
  margin-bottom: 16px;
}

.eyebrow {
  margin: 0 0 7px;
  color: #2563eb;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: .14em;
}

h1 {
  margin: 0;
  font-size: 28px;
  letter-spacing: -.02em;
}

.subtitle {
  margin: 7px 0 0;
  color: #718096;
  font-size: 14px;
}

.registry-switcher {
  min-width: 230px;
  max-width: 340px;
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 12px;
  border: 1px solid #cfd8e6;
  border-radius: 8px;
  background: #fff;
  color: #334155;
  font: inherit;
  font-size: 13px;
  font-weight: 650;
  cursor: pointer;
}

.registry-switcher-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.registry-switcher .el-icon {
  flex: 0 0 auto;
  margin-left: auto;
  color: #64748b;
}

.registry-dot {
  width: 8px;
  height: 8px;
  flex: 0 0 auto;
  border-radius: 50%;
  background: #22c55e;
  box-shadow: 0 0 0 3px #dcfce7;
}

.selection-icon {
  width: 16px;
}

.namespace-name-cell {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.registry-overview {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto auto auto;
  align-items: center;
  gap: 20px;
  margin-bottom: 12px;
  padding: 13px 15px;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  background: #fff;
  box-shadow: 0 8px 22px rgba(15, 23, 42, .035);
}

.registry-identity {
  min-width: 0;
}

.registry-identity > div {
  display: flex;
  align-items: baseline;
  gap: 10px;
}
.registry-overview--skeleton .registry-identity > div { align-items: flex-start; flex-direction: column; gap: 7px; }

.registry-identity strong {
  color: #1f2937;
  font-size: 14px;
}

.registry-identity span {
  color: #64748b;
  font-size: 11px;
}

.registry-identity code {
  display: block;
  overflow: hidden;
  margin-top: 4px;
  color: #64748b;
  font-family: var(--app-font-mono);
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.overview-metric {
  min-width: 82px;
  padding-left: 18px;
  border-left: 1px solid #e5eaf1;
}

.overview-metric span {
  display: block;
  color: #64748b;
  font-size: 10px;
}

.overview-metric strong {
  display: block;
  margin-top: 2px;
  font-size: 18px;
}

.workspace-card,
.empty-catalog-card {
  min-height: 360px;
  overflow: hidden;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  background: #fff;
  box-shadow: 0 10px 28px rgba(15, 23, 42, .04);
}

.workspace-card {
  padding: 0 16px 16px;
}
.registry-workspace-skeleton { padding-top: 14px; }
.registry-workspace-skeleton__tabs { display: flex; gap: 28px; min-height: 40px; align-items: center; border-bottom: 1px solid #e4e7ed; }
.registry-workspace-skeleton__row { display: grid; grid-template-columns: minmax(180px, 1fr) minmax(150px, .8fr) minmax(360px, 1.8fr) 110px minmax(180px, 1fr); gap: 20px; align-items: center; min-height: 52px; padding: 0 12px; box-sizing: border-box; border-bottom: 1px solid #ebeef5; }
.registry-workspace-skeleton__row:last-child { border-bottom: 0; }

.empty-catalog-card {
  display: grid;
  place-items: center;
}

.tab-label {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}

.tab-label em {
  color: #94a3b8;
  font-size: 11px;
  font-style: normal;
}

.tab-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 2px 0 12px;
}

.repository-toolbar .el-input {
  max-width: 360px;
}

.repository-toolbar .el-select {
  width: 220px;
}

.repository-toolbar :deep(.el-select__wrapper) {
  min-height: var(--el-component-size);
}

.repository-toolbar .el-button {
  margin-left: auto;
}

.namespace-toolbar .el-input {
  max-width: 360px;
}

.namespace-toolbar .el-button {
  margin-left: auto;
}

.repository-name {
  overflow: hidden;
  min-width: 0;
  max-width: 100%;
  padding: 0;
  border: 0;
  background: none;
  color: #263247;
  font: inherit;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
}

.repository-name-cell {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  max-width: 100%;
  vertical-align: middle;
}

.repository-name:hover {
  color: #2563eb;
}

.repository-address {
  color: #536174;
  font-family: var(--app-font-mono);
  font-size: 12px;
}

.health-status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #059669;
}

.health-status-icon {
  color: #22c55e;
  font-size: 14px;
}

.health-status.unhealthy {
  color: #dc2626;
}

.health-status.unhealthy::before {
  content: "";
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #ef4444;
}

.health-status.unknown {
  color: #64748b;
}

.health-status.unknown::before {
  content: "";
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #94a3b8;
}

.table-actions {
  display: flex;
  align-items: center;
  white-space: nowrap;
}

.disabled-menu-label {
  display: block;
  width: 100%;
}

.credential-group-title {
  margin: 12px 0 8px;
  color: #536174;
  font-size: 13px;
  font-weight: 650;
}

.danger-copy {
  margin: 0 0 12px;
  color: #4b5563;
  line-height: 1.6;
}

.danger-copy.strong {
  margin-top: 12px;
  color: #b91c1c;
  font-weight: 700;
}

.registry-overlay-form {
  display: grid;
  gap: 20px;
}

:deep(.registry-dropdown .is-selected-registry) {
  color: #2563eb;
  background: #eff6ff;
}

:deep(.workspace-card .el-tabs__header) {
  margin-bottom: 12px;
}

:deep(.workspace-card .el-table) {
  --el-table-header-bg-color: #f8fafc;
  --el-table-border-color: #e8edf4;
}

:deep(.workspace-card .el-empty) {
  padding: 54px 0;
}

:deep(.table-actions .el-button + .el-button) {
  margin-left: 8px;
}

:deep(.table-actions > .ui-menu-trigger) {
  flex: 0 0 auto;
  margin-left: 8px;
}

@media (max-width: 560px) {
  .registry-page {
    padding: 18px 12px;
  }

  .page-header {
    align-items: stretch;
    flex-direction: column;
  }

  .registry-switcher {
    width: 100%;
    max-width: none;
  }

  .registry-overview {
    grid-template-columns: 1fr 1fr;
  }

  .registry-identity {
    grid-column: 1 / -1;
  }

  .overview-metric {
    padding-left: 0;
    border-left: 0;
  }

  .repository-toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .repository-toolbar .el-input,
  .repository-toolbar .el-select {
    width: 100%;
    max-width: none;
  }

  .repository-toolbar .el-button {
    margin-left: 0;
  }

  .namespace-toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .namespace-toolbar .el-input {
    width: 100%;
    max-width: none;
  }

  .namespace-toolbar .el-button {
    margin-left: 0;
  }

  .workspace-card {
    overflow-x: auto;
  }
}
</style>
