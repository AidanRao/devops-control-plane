# Image Registry Source Workspace Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the all-registry hierarchy with a selected-registry workspace containing a compact overview and separate repository and namespace tables.

**Architecture:** Keep the existing catalog API and mutation endpoints. Extract selection, counting, flattening, and filtering into a pure TypeScript page-model module covered by Vitest, while `ImageRegistryList.vue` owns Vue state, dialogs, routing, and Element Plus presentation.

**Tech Stack:** Vue 3, TypeScript, Element Plus, Vue Router, Vitest, Vite.

---

## File Structure

- `frontend/package.json`: add the frontend unit-test command and Vitest dependency.
- `frontend/package-lock.json`: lock the new test dependency.
- `frontend/src/features/image-registries/model/registryWorkspace.ts`: pure selected-registry, count, flattening, option, and filtering functions.
- `frontend/src/features/image-registries/model/registryWorkspace.test.ts`: unit tests for the workspace read model.
- `frontend/src/views/ImageRegistryList.vue`: selected-registry UI, compact overview, tabs, tables, scoped dialogs, and empty states.

### Task 1: Add the Tested Registry Workspace Model

**Files:**
- Modify: `frontend/package.json`
- Modify: `frontend/package-lock.json`
- Create: `frontend/src/features/image-registries/model/registryWorkspace.test.ts`
- Create: `frontend/src/features/image-registries/model/registryWorkspace.ts`

- [ ] **Step 1: Add Vitest to the frontend toolchain**

Add the script and development dependency:

```json
{
  "scripts": {
    "test": "vitest run",
    "dev": "vite",
    "build": "vue-tsc --noEmit && vite build",
    "preview": "vite preview"
  },
  "devDependencies": {
    "@types/node": "^22.7.5",
    "@vitejs/plugin-vue": "^5.1.4",
    "typescript": "^5.6.3",
    "vite": "^5.4.10",
    "vitest": "^2.1.9",
    "vue-tsc": "^2.1.8"
  }
}
```

Run:

```bash
cd frontend && npm install
```

Expected: `package-lock.json` is updated and `npm ls vitest` reports the
installed version without dependency errors.

- [ ] **Step 2: Write failing selection and count tests**

Create `registryWorkspace.test.ts` with typed fixtures and these behaviors:

```ts
import { describe, expect, it } from 'vitest'
import type { ImageRegistryCatalogItem } from '@/api/imageRegistries'
import {
  repositoryCount,
  resolveSelectedRegistryId,
} from './registryWorkspace'

function registry(
  id: string,
  namespaceRepositories: number[],
): ImageRegistryCatalogItem {
  return {
    id,
    name: id,
    registry_type: 'aliyun_acr',
    registry_url: `${id}.example.com`,
    auth_config: {},
    created_at: '2026-06-25T00:00:00Z',
    updated_at: '2026-06-25T00:00:00Z',
    namespaces: namespaceRepositories.map((count, namespaceIndex) => ({
      id: `${id}-namespace-${namespaceIndex}`,
      registry_id: id,
      name: `namespace-${namespaceIndex}`,
      username: 'user',
      has_password: true,
      is_healthy: true,
      last_checked_at: '2026-06-25T00:00:00Z',
      repository_count: count,
      created_at: '2026-06-25T00:00:00Z',
      updated_at: '2026-06-25T00:00:00Z',
      repositories: Array.from({ length: count }, (_, repositoryIndex) => ({
        id: `${id}-repository-${namespaceIndex}-${repositoryIndex}`,
        registry_id: id,
        namespace_id: `${id}-namespace-${namespaceIndex}`,
        namespace: `namespace-${namespaceIndex}`,
        name: `repository-${repositoryIndex}`,
        registry_url: `${id}.example.com`,
        full_name: `${id}.example.com/namespace-${namespaceIndex}/repository-${repositoryIndex}`,
        is_healthy: true,
        last_checked_at: '2026-06-25T00:00:00Z',
        created_at: '2026-06-25T00:00:00Z',
        updated_at: '2026-06-25T00:00:00Z',
      })),
    })),
  }
}

describe('resolveSelectedRegistryId', () => {
  it('selects the first registry when no selection exists', () => {
    expect(resolveSelectedRegistryId([registry('first', []), registry('second', [])], ''))
      .toBe('first')
  })

  it('preserves a valid selection and falls back when it disappears', () => {
    const catalog = [registry('first', []), registry('second', [])]
    expect(resolveSelectedRegistryId(catalog, 'second')).toBe('second')
    expect(resolveSelectedRegistryId([catalog[0]], 'second')).toBe('first')
    expect(resolveSelectedRegistryId([], 'second')).toBe('')
  })
})

it('counts repositories across namespaces', () => {
  expect(repositoryCount(registry('first', [2, 3]))).toBe(5)
})
```

- [ ] **Step 3: Run the model test and verify RED**

Run:

```bash
cd frontend && npm test -- registryWorkspace.test.ts
```

Expected: FAIL because `registryWorkspace.ts` does not exist.

- [ ] **Step 4: Implement minimal selection and count functions**

Create `registryWorkspace.ts`:

```ts
import type {
  ImageRegistryCatalogItem,
  ImageRepository,
} from '@/api/imageRegistries'

export interface RegistryRepositoryRow extends ImageRepository {
  namespace_name: string
}

export function resolveSelectedRegistryId(
  catalog: ImageRegistryCatalogItem[],
  selectedId: string,
) {
  if (catalog.some(item => item.id === selectedId)) return selectedId
  return catalog[0]?.id ?? ''
}

export function repositoryCount(registry: ImageRegistryCatalogItem) {
  return registry.namespaces.reduce(
    (total, namespace) => total + namespace.repositories.length,
    0,
  )
}
```

- [ ] **Step 5: Run the model test and verify GREEN**

Run:

```bash
cd frontend && npm test -- registryWorkspace.test.ts
```

Expected: all three tests pass.

- [ ] **Step 6: Write failing flattening and combined-filter tests**

Extend `registryWorkspace.test.ts`:

```ts
import {
  filterRepositoryRows,
  flattenRepositories,
  namespaceOptions,
  repositoryCount,
  resolveSelectedRegistryId,
} from './registryWorkspace'

it('flattens repositories with their namespace names', () => {
  const rows = flattenRepositories(registry('first', [1, 1]))

  expect(rows.map(row => [row.namespace_name, row.name])).toEqual([
    ['namespace-0', 'repository-0'],
    ['namespace-1', 'repository-0'],
  ])
})

it('builds namespace filter options from the selected registry', () => {
  expect(namespaceOptions(registry('first', [1, 1]))).toEqual([
    { value: 'first-namespace-0', label: 'namespace-0' },
    { value: 'first-namespace-1', label: 'namespace-1' },
  ])
})

it('combines case-insensitive repository-name and namespace filters', () => {
  const selected = registry('first', [2, 1])
  selected.namespaces[0].repositories[0].name = 'API-Service'
  selected.namespaces[0].repositories[1].name = 'worker'
  selected.namespaces[1].repositories[0].name = 'api-console'
  const rows = flattenRepositories(selected)

  expect(filterRepositoryRows(rows, 'api', 'first-namespace-0').map(row => row.name))
    .toEqual(['API-Service'])
  expect(filterRepositoryRows(rows, 'API', '').map(row => row.name))
    .toEqual(['API-Service', 'api-console'])
})
```

- [ ] **Step 7: Run the new tests and verify RED**

Run:

```bash
cd frontend && npm test -- registryWorkspace.test.ts
```

Expected: FAIL because the flattening, options, and filtering functions are
not exported.

- [ ] **Step 8: Implement flattening, options, and filtering**

Add to `registryWorkspace.ts`:

```ts
export function flattenRepositories(
  registry: ImageRegistryCatalogItem,
): RegistryRepositoryRow[] {
  return registry.namespaces.flatMap(namespace =>
    namespace.repositories.map(repository => ({
      ...repository,
      namespace_name: namespace.name,
    })),
  )
}

export function namespaceOptions(registry: ImageRegistryCatalogItem) {
  return registry.namespaces.map(namespace => ({
    value: namespace.id,
    label: namespace.name,
  }))
}

export function filterRepositoryRows(
  rows: RegistryRepositoryRow[],
  repositoryName: string,
  namespaceId: string,
) {
  const keyword = repositoryName.trim().toLocaleLowerCase()
  return rows.filter(row =>
    (!keyword || row.name.toLocaleLowerCase().includes(keyword))
    && (!namespaceId || row.namespace_id === namespaceId),
  )
}
```

- [ ] **Step 9: Run the complete model suite and verify GREEN**

Run:

```bash
cd frontend && npm test -- registryWorkspace.test.ts
```

Expected: all model tests pass.

- [ ] **Step 10: Commit the model**

```bash
git add frontend/package.json frontend/package-lock.json \
  frontend/src/features/image-registries/model/registryWorkspace.ts \
  frontend/src/features/image-registries/model/registryWorkspace.test.ts
git commit -m "test: add registry workspace model"
```

### Task 2: Replace the Hierarchy with Registry Selection and Compact Overview

**Files:**
- Modify: `frontend/src/views/ImageRegistryList.vue`

- [ ] **Step 1: Add workspace state alongside the current hierarchy state**

Keep the current hierarchy state temporarily so the component remains
buildable until Task 3 replaces its template. Add:

```ts
import { computed, onMounted, reactive, ref, watch } from 'vue'
import {
  filterRepositoryRows,
  flattenRepositories,
  namespaceOptions,
  repositoryCount,
  resolveSelectedRegistryId,
} from '@/features/image-registries/model/registryWorkspace'

const selectedRegistryId = ref('')
const activeTab = ref<'repositories' | 'namespaces'>('repositories')
const repositoryQuery = ref('')
const namespaceFilterId = ref('')

const selectedRegistry = computed(() =>
  catalog.value.find(item => item.id === selectedRegistryId.value),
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

watch(selectedRegistryId, () => {
  repositoryQuery.value = ''
  namespaceFilterId.value = ''
})
```

- [ ] **Step 2: Make catalog reload preserve or select the correct registry**

Update `loadCatalog`:

```ts
async function loadCatalog(preferredRegistryId = selectedRegistryId.value) {
  loading.value = true
  try {
    catalog.value = await fetchImageRegistryCatalog()
    selectedRegistryId.value = resolveSelectedRegistryId(
      catalog.value,
      preferredRegistryId,
    )
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载镜像仓库失败'))
  } finally {
    loading.value = false
  }
}
```

Update `submitRegistry` to preserve the selected registry after edits and
select the API response after creation:

```ts
let preferredRegistryId = selectedRegistryId.value
if (editingRegistryId.value) {
  await updateImageRegistry(editingRegistryId.value, payload)
} else {
  const created = await createImageRegistry(payload)
  preferredRegistryId = created.id
}
registryDialogVisible.value = false
await loadCatalog(preferredRegistryId)
```

This uses the current API response contract without introducing a new
catalog endpoint or route.

- [ ] **Step 3: Scope add dialogs to the selected registry**

Replace global namespace options with selected-registry options:

```ts
function openNamespaceDialog(namespace?: ImageNamespace) {
  const registryId = namespace?.registry_id ?? selectedRegistryId.value
  if (!registryId) return
  editingNamespaceId.value = namespace?.id ?? ''
  Object.assign(namespaceForm, {
    registry_id: registryId,
    name: namespace?.name ?? '',
    username: namespace?.username ?? '',
    password: '',
  })
  namespaceDialogVisible.value = true
}

function openRepositoryDialog(repository?: ImageRepository) {
  if (!selectedRegistry.value?.namespaces.length) {
    activeTab.value = 'namespaces'
    ElMessage.warning('请先创建命名空间')
    return
  }
  editingRepositoryId.value = repository?.id ?? ''
  Object.assign(repositoryForm, {
    namespace_id: repository?.namespace_id
      || namespaceFilterId.value
      || selectedRegistry.value.namespaces[0].id,
    name: repository?.name ?? '',
  })
  repositoryDialogVisible.value = true
}
```

When editing an existing item, pass it directly. When adding, call the
function without arguments.

- [ ] **Step 4: Replace the page header and overview template**

Render:

```vue
<header class="page-header">
  <div>
    <p class="eyebrow">CONTAINER REGISTRY</p>
    <h1>镜像仓库</h1>
  </div>
  <el-dropdown v-if="selectedRegistry" trigger="click" @command="handleRegistryCommand">
    <button class="registry-switcher">
      <span class="registry-dot" />
      <span>{{ selectedRegistry.name }}</span>
      <el-icon><ArrowDown /></el-icon>
    </button>
    <template #dropdown>
      <el-dropdown-menu>
        <el-dropdown-item
          v-for="registry in catalog"
          :key="registry.id"
          :command="`select:${registry.id}`"
          :class="{ selected: registry.id === selectedRegistryId }"
        >
          <el-icon v-if="registry.id === selectedRegistryId"><Check /></el-icon>
          <span>{{ registry.name }}</span>
        </el-dropdown-item>
        <el-dropdown-item divided command="create">
          <el-icon><Plus /></el-icon>
          新增镜像源
        </el-dropdown-item>
      </el-dropdown-menu>
    </template>
  </el-dropdown>
</header>

<section v-if="selectedRegistry" class="registry-overview">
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
```

Add `handleRegistryCommand` and the one supported type label:

```ts
function handleRegistryCommand(command: string) {
  if (command === 'create') {
    openRegistryDialog()
    return
  }
  selectedRegistryId.value = command.replace('select:', '')
}

function registryTypeLabel(type: string) {
  return type === 'aliyun_acr' ? '阿里云 ACR' : type
}
```

Do not render a refresh action in the header or overview.

- [ ] **Step 5: Build and verify the additive workspace state**

Run:

```bash
cd frontend && npm run build
```

Expected: the existing hierarchy still renders and the frontend build passes.
Fix import and handler signature errors before continuing.

- [ ] **Step 6: Commit workspace selection and overview**

```bash
git add frontend/src/views/ImageRegistryList.vue
git commit -m "feat: add selected registry overview"
```

### Task 3: Add Repository and Namespace Tabs

**Files:**
- Modify: `frontend/src/views/ImageRegistryList.vue`

- [ ] **Step 1: Replace the hierarchy with Element Plus tabs**

Remove `searchQuery`, `expandedRegistries`, `expandedNamespaces`,
`filteredCatalog`, hierarchy toggle functions, and the old tree template.
Then use:

```vue
<section v-if="selectedRegistry" class="workspace-card">
  <el-tabs v-model="activeTab">
    <el-tab-pane name="repositories">
      <template #label>
        <span>镜像仓库列表 <em>{{ selectedRepositoryCount }}</em></span>
      </template>
      <!-- repository toolbar and table -->
    </el-tab-pane>
    <el-tab-pane name="namespaces">
      <template #label>
        <span>命名空间列表 <em>{{ selectedRegistry.namespaces.length }}</em></span>
      </template>
      <!-- namespace toolbar and table -->
    </el-tab-pane>
  </el-tabs>
</section>
```

- [ ] **Step 2: Add the repository toolbar and table**

Render the requested combined filters and status column:

```vue
<div class="tab-toolbar repository-toolbar">
  <el-input
    v-model="repositoryQuery"
    :prefix-icon="Search"
    clearable
    placeholder="输入仓库名筛选"
  />
  <el-select v-model="namespaceFilterId" clearable placeholder="全部命名空间">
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

<el-table v-if="filteredRepositories.length" :data="filteredRepositories">
  <el-table-column prop="name" label="仓库名称" min-width="180">
    <template #default="{ row }">
      <button class="repository-name" @click="openRepositoryDetail(row.id)">
        {{ row.name }}
      </button>
    </template>
  </el-table-column>
  <el-table-column prop="namespace_name" label="命名空间" min-width="150" />
  <el-table-column prop="full_name" label="镜像地址" min-width="360">
    <template #default="{ row }"><code>{{ row.full_name }}</code></template>
  </el-table-column>
  <el-table-column label="状态" width="110">
    <template #default="{ row }">
      <span :class="['health-status', { unhealthy: !row.is_healthy }]">
        {{ row.is_healthy ? '正常' : '异常' }}
      </span>
    </template>
  </el-table-column>
  <el-table-column label="操作" min-width="220" fixed="right">
    <template #default="{ row }">
      <el-button link type="primary" @click="openRepositoryDetail(row.id)">查看</el-button>
      <el-button link type="primary" @click="openRepositoryDialog(row)">编辑</el-button>
      <el-button link type="primary" @click="copyRepositoryAddress(row)">复制地址</el-button>
      <el-dropdown trigger="click" @command="removeRepository(row)">
        <el-button link :icon="MoreFilled" aria-label="更多操作" />
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item command="delete">删除</el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </template>
  </el-table-column>
</el-table>
```

Use a distinct empty state:

```vue
<el-empty
  v-else
  :description="selectedRepositories.length ? '没有匹配的镜像仓库' : '暂无镜像仓库'"
>
  <el-button
    v-if="!selectedRepositories.length"
    type="primary"
    @click="openRepositoryDialog()"
  >
    新增镜像仓库
  </el-button>
</el-empty>
```

- [ ] **Step 3: Add the namespace toolbar and table**

Render:

```vue
<div class="tab-toolbar namespace-toolbar">
  <span>管理当前镜像源的访问凭据。</span>
  <el-button type="primary" :icon="Plus" @click="openNamespaceDialog()">
    新增命名空间
  </el-button>
</div>

<el-table v-if="selectedRegistry.namespaces.length" :data="selectedRegistry.namespaces">
  <el-table-column prop="name" label="命名空间" min-width="220" />
  <el-table-column prop="username" label="用户名" min-width="180">
    <template #default="{ row }">{{ row.username || '—' }}</template>
  </el-table-column>
  <el-table-column prop="repository_count" label="仓库数" width="110" />
  <el-table-column label="状态" width="110">
    <template #default="{ row }">
      <span :class="['health-status', { unhealthy: !row.is_healthy }]">
        {{ row.is_healthy ? '正常' : '异常' }}
      </span>
    </template>
  </el-table-column>
  <el-table-column label="操作" min-width="180" fixed="right">
    <template #default="{ row }">
      <el-button link type="primary" @click="openNamespaceDialog(row)">编辑</el-button>
      <el-dropdown trigger="click">
        <el-button link :icon="MoreFilled" aria-label="更多操作" />
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item
              :disabled="row.repository_count > 0"
              @click="row.repository_count === 0 && removeNamespace(row)"
            >
              删除
            </el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </template>
  </el-table-column>
</el-table>
```

Keep the existing backend guard and add a tooltip to the disabled delete menu
label explaining `命名空间下存在仓库，无法删除`.

- [ ] **Step 4: Scope dialog selectors**

In the namespace dialog, replace the registry selector with a read-only field:

```vue
<el-form-item label="镜像源">
  <el-input :model-value="selectedRegistry?.name" disabled />
</el-form-item>
```

In the repository dialog, list only selected-registry namespaces:

```vue
<el-option
  v-for="option in selectedNamespaceOptions"
  :key="option.value"
  :label="option.label"
  :value="option.value"
/>
```

- [ ] **Step 5: Add the empty-catalog state**

Outside the selected-registry sections, render:

```vue
<el-empty v-else-if="!loading" description="暂无镜像源">
  <el-button type="primary" @click="openRegistryDialog()">新增镜像源</el-button>
</el-empty>
```

- [ ] **Step 6: Run unit tests and build**

Run:

```bash
cd frontend && npm test
cd frontend && npm run build
```

Expected: all Vitest tests pass; Vue type checking and Vite production build
complete successfully.

- [ ] **Step 7: Commit tabs and tables**

```bash
git add frontend/src/views/ImageRegistryList.vue
git commit -m "feat: add registry repository and namespace tabs"
```

### Task 4: Apply the Compact Layout and Responsive Styling

**Files:**
- Modify: `frontend/src/views/ImageRegistryList.vue`

- [ ] **Step 1: Remove obsolete hierarchy styles**

Delete styles for:

```text
catalog-card
catalog-table
catalog-head
catalog-row
level-registry
level-namespace
level-repository
expand-button
tree-line
node-icon
inline-empty
```

- [ ] **Step 2: Add the compact overview styles**

Use:

```css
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
}

.registry-identity { min-width: 0; }
.registry-identity > div { display: flex; align-items: baseline; gap: 10px; }
.registry-identity strong { color: #1f2937; font-size: 14px; }
.registry-identity span { color: #64748b; font-size: 11px; }
.registry-identity code {
  display: block;
  overflow: hidden;
  margin-top: 4px;
  color: #64748b;
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.overview-metric {
  min-width: 82px;
  padding-left: 18px;
  border-left: 1px solid #e5eaf1;
}
.overview-metric span { display: block; color: #64748b; font-size: 10px; }
.overview-metric strong { display: block; margin-top: 2px; font-size: 18px; }
```

- [ ] **Step 3: Add switcher, tab, table, and health styles**

Use:

```css
.registry-switcher {
  min-width: 230px;
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 12px;
  border: 1px solid #cfd8e6;
  border-radius: 8px;
  background: #fff;
  color: #334155;
  font-weight: 650;
  cursor: pointer;
}
.registry-switcher .el-icon { margin-left: auto; }
.registry-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #22c55e;
}
.workspace-card {
  overflow: hidden;
  padding: 0 16px 16px;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  background: #fff;
}
.tab-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 2px 0 12px;
}
.repository-toolbar .el-input { max-width: 360px; }
.repository-toolbar .el-select { width: 220px; }
.repository-toolbar .el-button { margin-left: auto; }
.namespace-toolbar { justify-content: space-between; color: #718096; font-size: 13px; }
.health-status {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: #059669;
}
.health-status::before {
  content: "";
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #22c55e;
}
.health-status.unhealthy { color: #dc2626; }
.health-status.unhealthy::before { background: #ef4444; }
```

- [ ] **Step 4: Add responsive wrapping**

Use:

```css
@media (max-width: 760px) {
  .registry-page { padding: 18px 12px; }
  .page-header { align-items: stretch; flex-direction: column; }
  .registry-switcher { width: 100%; }
  .registry-overview { grid-template-columns: 1fr 1fr; }
  .registry-identity { grid-column: 1 / -1; }
  .overview-metric { padding-left: 0; border-left: 0; }
  .repository-toolbar { align-items: stretch; flex-direction: column; }
  .repository-toolbar .el-input,
  .repository-toolbar .el-select { width: 100%; max-width: none; }
  .repository-toolbar .el-button { margin-left: 0; }
  .workspace-card { overflow-x: auto; }
}
```

- [ ] **Step 5: Run formatting checks, tests, and build**

Run:

```bash
git diff --check
cd frontend && npm test
cd frontend && npm run build
```

Expected: no whitespace errors; all tests pass; production build succeeds
without TypeScript errors.

- [ ] **Step 6: Commit the compact layout**

```bash
git add frontend/src/views/ImageRegistryList.vue
git commit -m "style: compact registry workspace layout"
```

### Task 5: Browser Acceptance Verification

**Files:**
- No source changes expected.

- [ ] **Step 1: Start the frontend with the project environment**

Run the application using the repository's existing development startup flow.
If starting services individually, activate the required backend environment:

```bash
conda activate devops-control-plane
```

Then start the backend and frontend using the existing project scripts.

- [ ] **Step 2: Verify initial selection and compact overview**

Open `/ui/image-registries` and confirm:

- The first catalog registry is selected.
- The dropdown lists every registry and ends with `新增镜像源`.
- The overview is a compact single row on desktop.
- The overview contains no refresh button.
- Counts match the selected catalog data.

- [ ] **Step 3: Verify repository filtering and actions**

Confirm:

- Repository tab is active by default.
- Name search is case-insensitive.
- Namespace selection filters rows.
- Both filters combine.
- Status shows `正常` or `异常`.
- View, edit, copy, and delete actions use existing behavior.

- [ ] **Step 4: Verify namespace tab and scoped creation**

Confirm:

- Namespace status column is visible.
- Add namespace uses the selected registry and cannot switch to another one.
- Add repository lists only namespaces from the selected registry.
- Empty namespaces can be deleted.
- Non-empty namespaces show the guarded delete explanation.

- [ ] **Step 5: Verify registry switching and empty states**

Confirm:

- Switching registry updates overview and both tab counts.
- Repository filters clear on registry switch.
- Empty registry, empty repository list, filtered-empty repository list, and
  empty namespace list render distinct messages.
- Creating a registry selects the newly created registry.

- [ ] **Step 6: Verify responsive behavior**

At a mobile-width viewport, confirm:

- Header and overview wrap without overlap.
- The switcher uses the available width.
- Filters stack vertically.
- Tables remain readable through horizontal scrolling.

- [ ] **Step 7: Run final automated verification**

Run:

```bash
cd frontend && npm test
cd frontend && npm run build
git diff --check
```

Expected: all tests pass, the production build succeeds, and there are no
whitespace errors.
