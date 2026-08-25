<script setup lang="ts">
import { computed } from 'vue'
import type {
  ImageNamespace,
  ImageRegistry,
  ImageRegistryCatalogItem,
  ImageRepository,
} from '@/entities/image-registry'
import { registryTypeLabel } from '@/features/image-registries/manage/model/registryWorkspace'
import { UiSkeleton } from '@/shared/ui'
import ImageRegistryContextSwitcher from './ImageRegistryContextSwitcher.vue'

const props = withDefaults(defineProps<{
  catalog: ImageRegistryCatalogItem[]
  registry: ImageRegistry | null
  namespace?: ImageNamespace | null
  repository?: ImageRepository | null
  namespaces?: ImageNamespace[]
  repositories?: ImageRepository[]
  initialLoading?: boolean
  catalogLoading?: boolean
  catalogError?: string
  showRegistryActions?: boolean
  showDetailContext?: boolean
}>(), {
  namespace: null,
  repository: null,
  namespaces: () => [],
  repositories: () => [],
  initialLoading: false,
  catalogLoading: false,
  catalogError: '',
  showRegistryActions: false,
  showDetailContext: false,
})

const emit = defineEmits<{
  selectRegistry: [id: string]
  selectNamespace: [id: string]
  selectRepository: [id: string]
  clearNamespace: []
  clearRepository: []
  createRegistry: []
  editRegistry: []
  openDirectory: []
}>()

const registryItems = computed(() => {
  const items = props.catalog.map(item => ({
    id: item.id,
    name: item.name,
    description: `${registryTypeLabel(item.registry_type)} · ${item.registry_url}`,
  }))
  if (props.registry && !items.some(item => item.id === props.registry?.id)) {
    items.unshift({
      id: props.registry.id,
      name: props.registry.name,
      description: `${registryTypeLabel(props.registry.registry_type)} · ${props.registry.registry_url}`,
    })
  }
  return items
})

const namespaceItems = computed(() => props.namespaces.map(item => ({
  id: item.id,
  name: item.name,
  description: `${item.repository_count} 个仓库`,
})))

const repositoryItems = computed(() => props.repositories.map(item => ({
  id: item.id,
  name: item.name,
  description: item.full_name,
})))

const registryActions = computed(() => props.showRegistryActions
  ? [
      { id: 'edit', label: '编辑当前镜像源', disabled: !props.registry },
      { id: 'create', label: '新增镜像源' },
    ]
  : [])

function handleRegistryAction(action: string) {
  if (action === 'edit') emit('editRegistry')
  if (action === 'create') emit('createRegistry')
}
</script>

<template>
  <header class="image-registry-top-bar">
    <div class="image-registry-top-bar-context">
      <button
        type="button"
        class="image-registry-top-bar-directory"
        @click="emit('openDirectory')"
      >
        镜像仓库
      </button>
      <template v-if="showDetailContext">
        <span class="image-registry-top-bar-separator">/</span>
        <template v-if="initialLoading && !namespace && !repository">
          <UiSkeleton variant="rect" width="112px" height="32px" />
          <span class="image-registry-top-bar-separator">/</span>
          <UiSkeleton variant="rect" width="132px" height="32px" />
        </template>
        <template v-else>
          <ImageRegistryContextSwitcher
            label="切换命名空间"
            :current-id="namespace?.id || ''"
            :items="namespaceItems"
            placeholder="命名空间"
            search-placeholder="搜索命名空间..."
            empty-text="暂无命名空间"
            :loading="catalogLoading"
            :error="catalogError"
            :disabled="Boolean(catalogError && !catalog.length)"
            clearable-current
            @select="emit('selectNamespace', $event)"
            @clear="emit('clearNamespace')"
          />
          <span class="image-registry-top-bar-separator">/</span>
          <ImageRegistryContextSwitcher
            label="切换镜像仓库"
            :current-id="repository?.id || ''"
            :items="repositoryItems"
            placeholder="镜像仓库"
            search-placeholder="搜索镜像仓库..."
            empty-text="当前命名空间暂无仓库"
            :loading="catalogLoading"
            :error="catalogError"
            :disabled="Boolean(catalogError && !catalog.length)"
            clearable-current
            @select="emit('selectRepository', $event)"
            @clear="emit('clearRepository')"
          />
        </template>
      </template>
    </div>

    <div class="image-registry-top-bar-source">
      <UiSkeleton
        v-if="initialLoading && !registry"
        variant="rect"
        width="260px"
        height="42px"
      />
      <ImageRegistryContextSwitcher
        v-else-if="registry || catalog.length"
        label="切换镜像源"
        :current-id="registry?.id || ''"
        :items="registryItems"
        placeholder="选择镜像源"
        search-placeholder="搜索镜像源、类型或地址..."
        empty-text="暂无镜像源"
        :loading="catalogLoading"
        :error="catalogError"
        align="end"
        rich-trigger
        :searchable="false"
        :disabled="Boolean(catalogError && !catalog.length)"
        :actions="registryActions"
        @select="emit('selectRegistry', $event)"
        @action="handleRegistryAction"
      />
    </div>
  </header>
</template>

<style scoped>
.image-registry-top-bar {
  position: relative;
  z-index: 90;
  display: grid;
  height: var(--app-shell-header-height);
  min-height: var(--app-shell-header-height);
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  box-sizing: border-box;
  padding: 0 20px;
  background: #fff;
  border-bottom: 1px solid #e2e8f0;
}

.image-registry-top-bar-context,
.image-registry-top-bar-source {
  display: flex;
  overflow: hidden;
  min-width: 0;
  align-items: center;
}

.image-registry-top-bar-context {
  justify-self: start;
}

.image-registry-top-bar-source {
  justify-self: end;
}

.image-registry-top-bar-separator {
  flex: 0 0 auto;
  padding: 0 2px;
  color: #a1a1aa;
  font-size: 18px;
  font-weight: 300;
}

.image-registry-top-bar-directory {
  flex: 0 0 auto;
  height: 40px;
  padding: 0 10px;
  color: #18181b;
  background: transparent;
  border: 0;
  border-radius: 8px;
  font: inherit;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
}

.image-registry-top-bar-directory:hover,
.image-registry-top-bar-directory:focus-visible {
  background: #f1f1f1;
  outline: none;
}

@media (max-width: 760px) {
  .image-registry-top-bar {
    grid-template-columns: minmax(0, 1fr) 168px;
    padding: 0 10px;
  }

  .image-registry-top-bar-context :deep(.image-registry-context-trigger) {
    max-width: 112px;
  }

  .image-registry-top-bar-source :deep(.image-registry-context-trigger.is-rich) {
    width: 168px;
    max-width: 168px;
  }
}
</style>
