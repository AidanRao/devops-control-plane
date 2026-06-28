# Frontend FSD Refactor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reorganize the Vue frontend into Feature-Sliced Design while preserving current UI behavior and visual output.

**Architecture:** Move app bootstrapping, pages, widgets, features, entities, and shared utilities into explicit FSD layers. Split cross-domain API modules into entity-owned APIs, centralize shared infrastructure, and enforce downward-only imports with ESLint. Existing icon packages and icon choices must be moved unchanged.

**Tech Stack:** Vue 3, Vite, TypeScript, Pinia, Vue Router, Element Plus, axios, Vitest, @vueuse/core, ESLint boundary tooling.

---

## File Structure Map

Create these layer roots:

- `frontend/src/app`: application provider, router, and global style entrypoints.
- `frontend/src/pages`: route-level page components moved from `frontend/src/views`.
- `frontend/src/widgets`: page-level composite UI moved from current shared components.
- `frontend/src/features`: user workflows and business actions.
- `frontend/src/entities`: business entity APIs, types, model helpers, and small entity UI.
- `frontend/src/shared`: generic API client, utility libraries, and business-agnostic UI.

Primary file ownership after migration:

- `frontend/src/main.ts`: create and mount the app through `app/providers`.
- `frontend/src/app/providers/index.ts`: install Pinia, router, and Element Plus.
- `frontend/src/app/router/index.ts`: Vue Router instance importing only from `pages/*`.
- `frontend/src/app/styles/index.ts`: Element Plus CSS, font imports, and app-level CSS imports.
- `frontend/src/shared/api/http.ts`: axios instance and SSO redirect logic moved from `api/http.ts`.
- `frontend/src/shared/api/types.ts`: common `ItemsResponse<T>` and `PageResponse<T>` response shapes.
- `frontend/src/shared/lib/time.ts`: backend timestamp parsing and formatting helpers.
- `frontend/src/shared/lib/errors.ts`: `getErrorMessage(error, fallback)`.
- `frontend/src/shared/lib/clipboard.ts`: clipboard helper using `@vueuse/core`.
- `frontend/src/entities/*/api/*.ts`: entity API clients.
- `frontend/src/entities/*/model/types.ts`: entity DTO and domain types.
- `frontend/src/pages/*/ui/*.vue`: route pages.
- `frontend/src/widgets/*/ui/*.vue`: composite widgets.
- `frontend/src/features/*/*`: business workflows.

Old directories to remove after imports are migrated:

- `frontend/src/views`
- `frontend/src/components`
- `frontend/src/api`
- `frontend/src/stores`
- `frontend/src/composables`
- `frontend/src/utils`
- `frontend/src/router`

## Dependency Rules

Enforce this layer order:

```text
app -> pages -> widgets -> features -> entities -> shared
```

No layer may import upward. `app/router` imports pages only. `shared` must not import from any business layer. Each slice should expose `index.ts` when another slice imports it.

## Task 1: Add Shared Infrastructure and Dependencies

**Files:**
- Create: `frontend/src/shared/api/http.ts`
- Create: `frontend/src/shared/api/types.ts`
- Create: `frontend/src/shared/api/index.ts`
- Create: `frontend/src/shared/lib/time.ts`
- Create: `frontend/src/shared/lib/errors.ts`
- Create: `frontend/src/shared/lib/clipboard.ts`
- Create: `frontend/src/shared/lib/time.test.ts`
- Create: `frontend/src/shared/lib/errors.test.ts`
- Modify: `frontend/package.json`
- Modify: `frontend/package-lock.json`

- [ ] **Step 1: Install VueUse**

Run:

```bash
cd frontend
npm install @vueuse/core
```

Expected: `package.json` contains `@vueuse/core` in `dependencies`, and `package-lock.json` is updated.

- [ ] **Step 2: Write shared time tests**

Create `frontend/src/shared/lib/time.test.ts`:

```ts
import { describe, expect, it, vi } from 'vitest'
import {
  formatAbsoluteTime,
  formatChartTime,
  formatRelative,
  parseServerTime,
} from './time'

describe('shared time helpers', () => {
  it('parses timezone-less backend timestamps as UTC', () => {
    expect(parseServerTime('2026-06-28T12:00:00')).toBe(
      new Date('2026-06-28T12:00:00Z').getTime(),
    )
  })

  it('keeps timestamps with explicit timezone unchanged', () => {
    expect(parseServerTime('2026-06-28T12:00:00+08:00')).toBe(
      new Date('2026-06-28T12:00:00+08:00').getTime(),
    )
  })

  it('returns an empty display marker for invalid values', () => {
    expect(formatAbsoluteTime(null)).toBe('-')
    expect(formatChartTime('')).toBe('-')
  })

  it('formats relative time against the current clock', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-06-28T12:01:30Z'))

    expect(formatRelative('2026-06-28T12:00:00')).toBe('1m 前')

    vi.useRealTimers()
  })
})
```

- [ ] **Step 3: Write shared error tests**

Create `frontend/src/shared/lib/errors.test.ts`:

```ts
import { describe, expect, it } from 'vitest'
import { getErrorMessage } from './errors'

describe('getErrorMessage', () => {
  it('reads FastAPI string detail', () => {
    expect(getErrorMessage({ response: { data: { detail: 'bad request' } } }, 'fallback')).toBe(
      'bad request',
    )
  })

  it('reads object detail message', () => {
    expect(
      getErrorMessage(
        { response: { data: { detail: { message: 'validation failed' } } } },
        'fallback',
      ),
    ).toBe('validation failed')
  })

  it('falls back to Error.message', () => {
    expect(getErrorMessage(new Error('network down'), 'fallback')).toBe('network down')
  })

  it('falls back to the provided message', () => {
    expect(getErrorMessage({}, 'fallback')).toBe('fallback')
  })
})
```

- [ ] **Step 4: Run shared tests and verify they fail**

Run:

```bash
cd frontend
npm test -- src/shared/lib/time.test.ts src/shared/lib/errors.test.ts
```

Expected: FAIL because `./time` and `./errors` do not exist yet.

- [ ] **Step 5: Add shared API and lib implementations**

Create `frontend/src/shared/api/http.ts`:

```ts
import axios from 'axios'

function currentNextPath() {
  return `${window.location.pathname}${window.location.search}${window.location.hash}`
}

function resolveLoginUrl(error: unknown) {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  if (detail && typeof detail === 'object' && 'login_url' in detail) {
    const loginUrl = (detail as { login_url?: unknown }).login_url
    if (typeof loginUrl === 'string') return loginUrl
  }
  return `/auth/sso/login?next=${encodeURIComponent(currentNextPath())}`
}

const http = axios.create({
  baseURL: '/',
  timeout: 15000,
})

http.interceptors.response.use(
  (resp) => resp,
  (error) => {
    if (error?.response?.status === 401 && typeof window !== 'undefined') {
      window.location.assign(resolveLoginUrl(error))
    }
    return Promise.reject(error)
  },
)

export default http
```

Create `frontend/src/shared/api/types.ts`:

```ts
export interface ItemsResponse<T> {
  items: T[]
}

export interface PageResponse<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}
```

Create `frontend/src/shared/api/index.ts`:

```ts
export { default as http } from './http'
export type { ItemsResponse, PageResponse } from './types'
```

Create `frontend/src/shared/lib/time.ts`:

```ts
const EMPTY_TIME = '-'

export function parseServerTime(iso?: string | null): number {
  if (!iso) return Number.NaN

  const value = iso.trim()
  if (!value) return Number.NaN

  const hasTimezone = /(?:Z|[+-]\d{2}:\d{2})$/i.test(value)
  const normalized = hasTimezone ? value : `${value}Z`
  return new Date(normalized).getTime()
}

export function formatRelative(iso?: string | null): string {
  if (!iso) return '—'
  const t = parseServerTime(iso)
  if (Number.isNaN(t)) return '—'
  const diffMs = Date.now() - t
  if (diffMs < 0) return '刚刚'
  const s = Math.floor(diffMs / 1000)
  if (s < 5) return '刚刚'
  if (s < 60) return `${s}s 前`
  const m = Math.floor(s / 60)
  if (m < 60) return `${m}m 前`
  const h = Math.floor(m / 60)
  if (h < 24) return `${h}h 前`
  const d = Math.floor(h / 24)
  return `${d}d 前`
}

export function heartbeatLevel(iso?: string | null): 'green' | 'yellow' | 'red' {
  if (!iso) return 'red'
  const t = parseServerTime(iso)
  if (Number.isNaN(t)) return 'red'
  const diffMs = Date.now() - t
  if (diffMs < 30_000) return 'green'
  if (diffMs < 120_000) return 'yellow'
  return 'red'
}

export function formatAbsoluteTime(value?: string | null): string {
  const t = parseServerTime(value)
  if (Number.isNaN(t)) return EMPTY_TIME
  return new Date(t).toLocaleString()
}

export function formatDateTime(value?: string | null): string {
  const t = parseServerTime(value)
  if (Number.isNaN(t)) return EMPTY_TIME
  return new Date(t).toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

export function formatChartTime(value?: string | null): string {
  const t = parseServerTime(value)
  if (Number.isNaN(t)) return EMPTY_TIME
  return new Date(t).toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}
```

Create `frontend/src/shared/lib/errors.ts`:

```ts
export function getErrorMessage(error: unknown, fallback: string): string {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (detail && typeof detail === 'object' && 'message' in detail) {
    const message = (detail as { message?: unknown }).message
    if (typeof message === 'string') return message
  }
  if (error instanceof Error && error.message) return error.message
  const message = (error as { message?: unknown })?.message
  return typeof message === 'string' && message ? message : fallback
}
```

Create `frontend/src/shared/lib/clipboard.ts`:

```ts
import { useClipboard } from '@vueuse/core'

export function useCopyText() {
  const clipboard = useClipboard({ legacy: true })

  async function copyText(text: string) {
    await clipboard.copy(text)
  }

  return {
    copyText,
    copied: clipboard.copied,
    isSupported: clipboard.isSupported,
  }
}
```

- [ ] **Step 6: Run shared tests and verify they pass**

Run:

```bash
cd frontend
npm test -- src/shared/lib/time.test.ts src/shared/lib/errors.test.ts
```

Expected: PASS.

- [ ] **Step 7: Commit shared infrastructure**

Run:

```bash
git add frontend/package.json frontend/package-lock.json frontend/src/shared
git commit -m "feat(frontend): add shared fsd infrastructure"
```

Expected: commit succeeds with only shared infrastructure and dependency files.

## Task 2: Move App Bootstrap and Router

**Files:**
- Create: `frontend/src/app/providers/index.ts`
- Create: `frontend/src/app/router/index.ts`
- Create: `frontend/src/app/styles/index.ts`
- Modify: `frontend/src/main.ts`
- Delete: `frontend/src/router/index.ts`

- [ ] **Step 1: Create app providers**

Create `frontend/src/app/providers/index.ts`:

```ts
import type { App } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import { router } from '@/app/router'

export function installAppProviders(app: App<Element>) {
  app.use(createPinia())
  app.use(router)
  app.use(ElementPlus)
}
```

- [ ] **Step 2: Create app styles entrypoint**

Create `frontend/src/app/styles/index.ts`:

```ts
import 'element-plus/dist/index.css'
import '@fontsource-variable/jetbrains-mono'
import '@fontsource/ibm-plex-sans/400.css'
import '@fontsource/ibm-plex-sans/500.css'
import '@fontsource/ibm-plex-sans/600.css'
```

- [ ] **Step 3: Move router into app layer with temporary page imports**

Create `frontend/src/app/router/index.ts` with the same routes as the current router, still importing old views until pages are moved:

```ts
import { createRouter, createWebHistory } from 'vue-router'
import AgentList from '@/views/AgentList.vue'
import AgentDetail from '@/views/AgentDetail.vue'
import ErrorPage from '@/views/ErrorPage.vue'
import ProjectList from '@/views/ProjectList.vue'
import ProjectDetail from '@/views/ProjectDetail.vue'
import ServiceCreate from '@/views/ServiceCreate.vue'
import ServiceDetail from '@/views/ServiceDetail.vue'
import DeploymentDetail from '@/views/DeploymentDetail.vue'
import ImageBuildDetail from '@/views/ImageBuildDetail.vue'
import ImageRegistryList from '@/views/ImageRegistryList.vue'
import ImageRepositoryDetail from '@/views/ImageRepositoryDetail.vue'

export const router = createRouter({
  history: createWebHistory('/ui/'),
  routes: [
    { path: '/', name: 'overview', component: AgentList },
    { path: '/agents', name: 'agents', component: AgentList },
    { path: '/agents/:deviceId', name: 'agent-detail', component: AgentDetail, props: true },
    { path: '/projects', name: 'projects', component: ProjectList },
    { path: '/projects/:projectId', name: 'project-detail', component: ProjectDetail, props: true },
    {
      path: '/projects/:projectId/services/new',
      name: 'service-create',
      component: ServiceCreate,
      props: true,
    },
    {
      path: '/projects/:projectId/services/:serviceId',
      name: 'service-detail',
      component: ServiceDetail,
      props: true,
    },
    { path: '/deployments/:deploymentId', name: 'deployment-detail', component: DeploymentDetail, props: true },
    { path: '/image-builds/:buildId', name: 'image-build-detail', component: ImageBuildDetail, props: true },
    { path: '/image-registries', name: 'image-registries', component: ImageRegistryList },
    {
      path: '/image-registries/repositories/:repositoryId',
      name: 'image-repository-detail',
      component: ImageRepositoryDetail,
      props: true,
    },
    { path: '/error', name: 'error', component: ErrorPage },
  ],
})
```

- [ ] **Step 4: Update main entrypoint**

Modify `frontend/src/main.ts`:

```ts
import { createApp } from 'vue'
import App from './App.vue'
import { installAppProviders } from './app/providers'
import './app/styles'

const app = createApp(App)
installAppProviders(app)
app.mount('#app')
```

- [ ] **Step 5: Remove old router**

Delete `frontend/src/router/index.ts`.

- [ ] **Step 6: Run build**

Run:

```bash
cd frontend
npm run build
```

Expected: PASS.

- [ ] **Step 7: Commit app bootstrap move**

Run:

```bash
git add frontend/src/main.ts frontend/src/app frontend/src/router
git commit -m "refactor(frontend): move app bootstrap into fsd app layer"
```

Expected: commit succeeds.

## Task 3: Split Entity APIs and Types

**Files:**
- Create: `frontend/src/entities/project/model/types.ts`
- Create: `frontend/src/entities/project/api/projectApi.ts`
- Create: `frontend/src/entities/project/index.ts`
- Create: `frontend/src/entities/project-network/model/types.ts`
- Create: `frontend/src/entities/project-network/api/projectNetworkApi.ts`
- Create: `frontend/src/entities/project-network/index.ts`
- Create: `frontend/src/entities/service/model/types.ts`
- Create: `frontend/src/entities/service/api/serviceApi.ts`
- Create: `frontend/src/entities/service/index.ts`
- Create: `frontend/src/entities/deployment/model/types.ts`
- Create: `frontend/src/entities/deployment/api/deploymentApi.ts`
- Create: `frontend/src/entities/deployment/index.ts`
- Create: `frontend/src/entities/image-build/model/types.ts`
- Create: `frontend/src/entities/image-build/api/imageBuildApi.ts`
- Create: `frontend/src/entities/image-build/index.ts`
- Create: `frontend/src/entities/image-registry/model/types.ts`
- Create: `frontend/src/entities/image-registry/api/imageRegistryApi.ts`
- Create: `frontend/src/entities/image-registry/index.ts`
- Create: `frontend/src/entities/agent/model/types.ts`
- Create: `frontend/src/entities/agent/api/agentApi.ts`
- Create: `frontend/src/entities/agent/index.ts`
- Create: `frontend/src/entities/terminal-session/model/types.ts`
- Create: `frontend/src/entities/terminal-session/api/terminalSessionApi.ts`
- Create: `frontend/src/entities/terminal-session/index.ts`
- Create: `frontend/src/entities/command/model/types.ts`
- Create: `frontend/src/entities/command/api/commandApi.ts`
- Create: `frontend/src/entities/command/index.ts`
- Modify imports in all current files that read from `@/api/*`
- Delete: `frontend/src/api/http.ts`
- Delete: `frontend/src/api/deployments.ts`
- Delete: `frontend/src/api/agents.ts`
- Delete: `frontend/src/api/imageRegistries.ts`
- Delete: `frontend/src/api/terminalSessions.ts`
- Delete: `frontend/src/api/commands.ts`
- Delete: `frontend/src/api/serviceBuildPrechecks.ts` after its API is moved to `features/services/create/api/serviceBuildPrecheckApi.ts`

- [ ] **Step 1: Create project entity**

Create `frontend/src/entities/project/model/types.ts`:

```ts
export interface Project {
  id: string
  name: string
  description: string
  created_at: string
  updated_at: string
}

export interface ProjectPayload {
  name: string
  description: string
}
```

Create `frontend/src/entities/project/api/projectApi.ts`:

```ts
import { http, type ItemsResponse } from '@/shared/api'
import type { Project, ProjectPayload } from '../model/types'

export async function fetchProjects(): Promise<Project[]> {
  const { data } = await http.get<ItemsResponse<Project>>('/api/projects')
  return data?.items ?? []
}

export async function createProject(payload: ProjectPayload): Promise<Project> {
  const { data } = await http.post<Project>('/api/projects', payload)
  return data
}

export async function updateProject(projectId: string, payload: ProjectPayload): Promise<Project> {
  const { data } = await http.put<Project>(`/api/projects/${encodeURIComponent(projectId)}`, payload)
  return data
}

export async function fetchProject(projectId: string): Promise<Project> {
  const { data } = await http.get<Project>(`/api/projects/${encodeURIComponent(projectId)}`)
  return data
}
```

Create `frontend/src/entities/project/index.ts`:

```ts
export * from './api/projectApi'
export type * from './model/types'
```

- [ ] **Step 2: Create project-network entity**

Create `frontend/src/entities/project-network/model/types.ts`:

```ts
export interface ProjectNetwork {
  id: string
  project_id: string
  name: string
  docker_name: string
  driver: 'bridge'
  created_at: string
  updated_at: string
}

export interface ProjectNetworkPayload {
  name: string
  docker_name: string
}
```

Create `frontend/src/entities/project-network/api/projectNetworkApi.ts`:

```ts
import { http, type ItemsResponse } from '@/shared/api'
import type { ProjectNetwork, ProjectNetworkPayload } from '../model/types'

export async function fetchProjectNetworks(projectId: string): Promise<ProjectNetwork[]> {
  const { data } = await http.get<ItemsResponse<ProjectNetwork>>(
    `/api/projects/${encodeURIComponent(projectId)}/networks`,
  )
  return data?.items ?? []
}

export async function createProjectNetwork(
  projectId: string,
  payload: ProjectNetworkPayload,
): Promise<ProjectNetwork> {
  const { data } = await http.post<ProjectNetwork>(
    `/api/projects/${encodeURIComponent(projectId)}/networks`,
    payload,
  )
  return data
}

export async function updateProjectNetwork(
  projectId: string,
  networkId: string,
  payload: ProjectNetworkPayload,
): Promise<ProjectNetwork> {
  const { data } = await http.put<ProjectNetwork>(
    `/api/projects/${encodeURIComponent(projectId)}/networks/${encodeURIComponent(networkId)}`,
    payload,
  )
  return data
}

export async function deleteProjectNetwork(projectId: string, networkId: string): Promise<void> {
  await http.delete(
    `/api/projects/${encodeURIComponent(projectId)}/networks/${encodeURIComponent(networkId)}`,
  )
}
```

Create `frontend/src/entities/project-network/index.ts`:

```ts
export * from './api/projectNetworkApi'
export type * from './model/types'
```

- [ ] **Step 3: Create service entity**

Create `frontend/src/entities/service/model/types.ts` by moving `BuildPlatform`, `DockerService`, `ServicePayload`, `ParsedComposeServiceConfig`, container status/log/resource types, and `ContainerActionResponse` from `frontend/src/api/deployments.ts`.

Create `frontend/src/entities/service/api/serviceApi.ts` with these functions moved unchanged except imports:

```ts
import { http, type ItemsResponse } from '@/shared/api'
import type {
  ContainerActionResponse,
  ContainerLogs,
  ContainerResourceHistory,
  ContainerStatus,
  DockerService,
  ParsedComposeServiceConfig,
  ServicePayload,
} from '../model/types'

export async function fetchServices(projectId: string): Promise<DockerService[]> {
  const { data } = await http.get<ItemsResponse<DockerService>>(
    `/api/projects/${encodeURIComponent(projectId)}/services`,
  )
  return data?.items ?? []
}

export async function createService(
  projectId: string,
  payload: ServicePayload,
): Promise<DockerService> {
  const { data } = await http.post<DockerService>(
    `/api/projects/${encodeURIComponent(projectId)}/services`,
    payload,
  )
  return data
}

export async function parseComposeServiceConfig(
  projectId: string,
  content: string,
): Promise<ParsedComposeServiceConfig> {
  const { data } = await http.post<ParsedComposeServiceConfig>(
    `/api/projects/${encodeURIComponent(projectId)}/services/compose/parse`,
    { content },
  )
  return data
}

export async function updateService(
  projectId: string,
  serviceId: string,
  payload: ServicePayload,
): Promise<DockerService> {
  const { data } = await http.put<DockerService>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}`,
    payload,
  )
  return data
}

export async function fetchService(projectId: string, serviceId: string): Promise<DockerService> {
  const { data } = await http.get<DockerService>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}`,
  )
  return data
}

export async function fetchContainerStatus(
  projectId: string,
  serviceId: string,
): Promise<ContainerStatus> {
  const { data } = await http.get<ContainerStatus>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container`,
  )
  return data
}

export async function fetchContainerResourceHistory(
  projectId: string,
  serviceId: string,
): Promise<ContainerResourceHistory> {
  const { data } = await http.get<ContainerResourceHistory>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/resources/history`,
  )
  return data
}

export async function fetchContainerLogs(
  projectId: string,
  serviceId: string,
): Promise<ContainerLogs> {
  const { data } = await http.get<ContainerLogs>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/logs`,
  )
  return data
}

export async function stopServiceContainer(
  projectId: string,
  serviceId: string,
): Promise<ContainerActionResponse> {
  const { data } = await http.post<ContainerActionResponse>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/stop`,
  )
  return data
}

export async function startServiceContainer(
  projectId: string,
  serviceId: string,
): Promise<ContainerActionResponse> {
  const { data } = await http.post<ContainerActionResponse>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/start`,
  )
  return data
}

export async function restartServiceContainer(
  projectId: string,
  serviceId: string,
): Promise<ContainerActionResponse> {
  const { data } = await http.post<ContainerActionResponse>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/restart`,
  )
  return data
}

export async function deleteServiceContainer(
  projectId: string,
  serviceId: string,
): Promise<ContainerActionResponse> {
  const { data } = await http.post<ContainerActionResponse>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container/delete`,
  )
  return data
}
```

Create `frontend/src/entities/service/index.ts`:

```ts
export * from './api/serviceApi'
export type * from './model/types'
```

- [ ] **Step 4: Create deployment and image-build entities**

Move deployment types and functions from `frontend/src/api/deployments.ts` into:

```text
frontend/src/entities/deployment/model/types.ts
frontend/src/entities/deployment/api/deploymentApi.ts
frontend/src/entities/deployment/index.ts
frontend/src/entities/image-build/model/types.ts
frontend/src/entities/image-build/api/imageBuildApi.ts
frontend/src/entities/image-build/index.ts
```

`deploymentApi.ts` must export `createDeployment`, `fetchDeployments`, and `fetchDeployment`.

`imageBuildApi.ts` must export `createImageBuild`, `fetchImageBuilds`, `fetchImageBuild`, and `fetchImageBuildBranches`.

Use `PageResponse<ImageBuild>` from `shared/api/types.ts` for paginated image builds.

- [ ] **Step 5: Create remaining entities**

Move current API files into these slices:

```text
frontend/src/api/agents.ts -> frontend/src/entities/agent
frontend/src/api/imageRegistries.ts -> frontend/src/entities/image-registry
frontend/src/api/terminalSessions.ts -> frontend/src/entities/terminal-session
frontend/src/api/commands.ts -> frontend/src/entities/command
```

Each slice must contain `api`, `model`, and `index.ts`. Keep function names and type names unchanged unless there is a collision.

- [ ] **Step 6: Move service build precheck API**

Move `frontend/src/api/serviceBuildPrechecks.ts` to:

```text
frontend/src/features/services/create/api/serviceBuildPrecheckApi.ts
```

Update `frontend/src/features/services/create/model/serviceBuildPrecheck.ts` to import from the new feature-local API file.

- [ ] **Step 7: Update all API imports**

Run:

```bash
cd frontend
rg "@/api/" src
```

Expected before edits: references are listed.

Replace imports:

- `@/api/deployments` -> relevant imports from `@/entities/project`, `@/entities/project-network`, `@/entities/service`, `@/entities/deployment`, and `@/entities/image-build`.
- `@/api/agents` -> `@/entities/agent`.
- `@/api/imageRegistries` -> `@/entities/image-registry`.
- `@/api/terminalSessions` -> `@/entities/terminal-session`.
- `@/api/commands` -> `@/entities/command`.
- `@/api/http` -> `@/shared/api`.

- [ ] **Step 8: Delete old API directory**

Delete `frontend/src/api` after `rg "@/api/" frontend/src` returns no matches.

- [ ] **Step 9: Run tests and build**

Run:

```bash
cd frontend
npm test
npm run build
```

Expected: both PASS.

- [ ] **Step 10: Commit entity API split**

Run:

```bash
git add frontend/src frontend/package.json frontend/package-lock.json
git commit -m "refactor(frontend): split api clients by fsd entity"
```

Expected: commit succeeds.

## Task 4: Move Pages, Widgets, and Existing Features

**Files:**
- Move: `frontend/src/views/*.vue` into `frontend/src/pages/*/ui/*.vue`
- Move: `frontend/src/components/Sidebar.vue` into `frontend/src/widgets/sidebar/ui/Sidebar.vue`
- Move: `frontend/src/components/TerminalConsole.vue` into `frontend/src/widgets/terminal-console/ui/TerminalConsole.vue`
- Move: `frontend/src/components/TerminalSessions.vue` into `frontend/src/widgets/terminal-sessions/ui/TerminalSessions.vue`
- Move: `frontend/src/components/service-detail/*` into `frontend/src/widgets/service-detail/ui` unless the component is a small entity UI.
- Move: `frontend/src/components/service-tabs/*` into `frontend/src/widgets/service-detail/ui/tabs`
- Move: `frontend/src/components/service-config/*` into `frontend/src/features/services/config/ui`
- Move: `frontend/src/components/ServiceConfigDialog.vue` into `frontend/src/features/services/config/ui/ServiceConfigDialog.vue`
- Move: `frontend/src/components/agent-detail/*` into `frontend/src/widgets/agent-detail/ui` or `frontend/src/features/agents/commands/ui`
- Move: `frontend/src/components/AgentTable.vue` into `frontend/src/entities/agent/ui/AgentTable.vue`
- Move: `frontend/src/components/StepNode.vue` and `frontend/src/components/StepDetailPanel.vue` into `frontend/src/entities/deployment/ui`
- Move: existing `frontend/src/features/services/create` files into `components` -> `ui` where appropriate.
- Move: existing `frontend/src/features/services/detail/styles/serviceDetail.css` into `frontend/src/widgets/service-detail/styles/serviceDetail.css`
- Move: existing `frontend/src/features/services/config/styles/serviceConfigSections.css` into `frontend/src/features/services/config/styles/serviceConfigSections.css`
- Move: existing `frontend/src/features/image-registries/model/*` into `frontend/src/features/image-registries/manage/model` unless used only by repository detail.

- [ ] **Step 1: Move route pages**

Create these files by moving old view contents without changing templates:

```text
frontend/src/pages/agents/ui/AgentsPage.vue
frontend/src/pages/agent-detail/ui/AgentDetailPage.vue
frontend/src/pages/projects/ui/ProjectsPage.vue
frontend/src/pages/project-detail/ui/ProjectDetailPage.vue
frontend/src/pages/service-create/ui/ServiceCreatePage.vue
frontend/src/pages/service-detail/ui/ServiceDetailPage.vue
frontend/src/pages/deployment-detail/ui/DeploymentDetailPage.vue
frontend/src/pages/image-build-detail/ui/ImageBuildDetailPage.vue
frontend/src/pages/image-registries/ui/ImageRegistriesPage.vue
frontend/src/pages/image-repository-detail/ui/ImageRepositoryDetailPage.vue
frontend/src/pages/error/ui/ErrorPage.vue
```

For each page directory, create `index.ts`:

```ts
export { default } from './ui/<PageFileName>.vue'
```

Replace `<PageFileName>` with the actual page file name.

- [ ] **Step 2: Update app router to import pages only**

Modify `frontend/src/app/router/index.ts` so imports look like:

```ts
import AgentsPage from '@/pages/agents'
import AgentDetailPage from '@/pages/agent-detail'
import ErrorPage from '@/pages/error'
import ProjectsPage from '@/pages/projects'
import ProjectDetailPage from '@/pages/project-detail'
import ServiceCreatePage from '@/pages/service-create'
import ServiceDetailPage from '@/pages/service-detail'
import DeploymentDetailPage from '@/pages/deployment-detail'
import ImageBuildDetailPage from '@/pages/image-build-detail'
import ImageRegistriesPage from '@/pages/image-registries'
import ImageRepositoryDetailPage from '@/pages/image-repository-detail'
```

Update route components to these page symbols.

- [ ] **Step 3: Move widgets and feature UI**

Move files with `git mv` when possible. After each move, update imports to the new slice public path.

Example for service detail widgets:

```ts
import ServiceHeader from '@/widgets/service-detail/ui/ServiceHeader.vue'
import ServiceDetailSidebar from '@/widgets/service-detail/ui/ServiceDetailSidebar.vue'
import OverviewTab from '@/widgets/service-detail/ui/tabs/OverviewTab.vue'
```

Example for config features:

```ts
import RuntimeSection from '@/features/services/config/ui/RuntimeSection.vue'
import {
  applyServiceConfigForm,
  createServiceConfigForm,
} from '@/features/services/config/model/serviceConfigForm'
```

- [ ] **Step 4: Move stores and composables by ownership**

Move current files:

```text
frontend/src/stores/agents.ts -> frontend/src/entities/agent/model/agentStore.ts
frontend/src/stores/commands.ts -> frontend/src/entities/command/model/commandStore.ts
frontend/src/composables/useTerminalHistory.ts -> frontend/src/entities/terminal-session/model/useTerminalHistory.ts
frontend/src/composables/useTerminalCwd.ts -> frontend/src/entities/terminal-session/model/useTerminalCwd.ts
frontend/src/composables/useTerminalSession.ts -> frontend/src/entities/terminal-session/model/useTerminalSession.ts
frontend/src/composables/useCommonCommands.ts -> frontend/src/features/agents/commands/model/useCommonCommands.ts
frontend/src/composables/useCommandExecutor.ts -> frontend/src/features/agents/commands/model/useCommandExecutor.ts
frontend/src/utils/time.ts -> deleted after imports use shared/lib/time.ts
```

Update imports to the owning slice.

- [ ] **Step 5: Replace repeated utility imports**

Replace local time, error, and clipboard implementations:

```ts
import { formatAbsoluteTime, formatChartTime, formatDateTime, formatRelative } from '@/shared/lib/time'
import { getErrorMessage } from '@/shared/lib/errors'
import { useCopyText } from '@/shared/lib/clipboard'
```

Do not replace icon imports or icon components.

- [ ] **Step 6: Remove old horizontal directories**

Run:

```bash
cd frontend
rg "@/views|@/components|@/stores|@/composables|@/utils|@/router" src
```

Expected: no matches.

Delete the old directories only after they are empty:

```text
frontend/src/views
frontend/src/components
frontend/src/stores
frontend/src/composables
frontend/src/utils
```

- [ ] **Step 7: Run tests and build**

Run:

```bash
cd frontend
npm test
npm run build
```

Expected: both PASS.

- [ ] **Step 8: Commit UI layer migration**

Run:

```bash
git add frontend/src
git commit -m "refactor(frontend): move pages widgets and features into fsd layers"
```

Expected: commit succeeds.

## Task 5: Add FSD Boundary Enforcement

**Files:**
- Create: `frontend/eslint.config.js`
- Modify: `frontend/package.json`
- Modify: `frontend/package-lock.json`

- [ ] **Step 1: Install lint dependencies**

Run:

```bash
cd frontend
npm install -D eslint @eslint/js typescript-eslint eslint-plugin-vue vue-eslint-parser eslint-plugin-boundaries
```

Expected: lint dependencies are added to `devDependencies`.

- [ ] **Step 2: Add ESLint config**

Create `frontend/eslint.config.js`:

```js
import js from '@eslint/js'
import boundaries from 'eslint-plugin-boundaries'
import vue from 'eslint-plugin-vue'
import vueParser from 'vue-eslint-parser'
import tseslint from 'typescript-eslint'

export default [
  {
    ignores: ['dist/**', '../app/static/**'],
  },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  ...vue.configs['flat/recommended'],
  {
    files: ['**/*.vue'],
    languageOptions: {
      parser: vueParser,
      parserOptions: {
        parser: tseslint.parser,
        extraFileExtensions: ['.vue'],
      },
    },
  },
  {
    plugins: {
      boundaries,
    },
    settings: {
      'boundaries/elements': [
        { type: 'app', pattern: 'src/app/**' },
        { type: 'pages', pattern: 'src/pages/**' },
        { type: 'widgets', pattern: 'src/widgets/**' },
        { type: 'features', pattern: 'src/features/**' },
        { type: 'entities', pattern: 'src/entities/**' },
        { type: 'shared', pattern: 'src/shared/**' },
      ],
    },
    rules: {
      'boundaries/element-types': [
        'error',
        {
          default: 'disallow',
          rules: [
            { from: 'app', allow: ['app', 'pages', 'widgets', 'features', 'entities', 'shared'] },
            { from: 'pages', allow: ['pages', 'widgets', 'features', 'entities', 'shared'] },
            { from: 'widgets', allow: ['widgets', 'features', 'entities', 'shared'] },
            { from: 'features', allow: ['features', 'entities', 'shared'] },
            { from: 'entities', allow: ['entities', 'shared'] },
            { from: 'shared', allow: ['shared'] },
          ],
        },
      ],
    },
  },
]
```

- [ ] **Step 3: Add lint script**

Modify `frontend/package.json` scripts:

```json
{
  "scripts": {
    "test": "vitest run",
    "dev": "vite",
    "build": "vue-tsc --noEmit && vite build",
    "preview": "vite preview",
    "lint": "eslint src"
  }
}
```

- [ ] **Step 4: Run lint and fix boundary violations**

Run:

```bash
cd frontend
npm run lint
```

Expected: PASS. If it fails, fix imports by moving code to the correct lower layer or exposing a slice `index.ts`; do not silence the rule.

- [ ] **Step 5: Run full verification**

Run:

```bash
cd frontend
npm test
npm run build
npm run lint
```

Expected: all PASS.

- [ ] **Step 6: Commit boundary enforcement**

Run:

```bash
git add frontend/package.json frontend/package-lock.json frontend/eslint.config.js frontend/src
git commit -m "chore(frontend): enforce fsd import boundaries"
```

Expected: commit succeeds.

## Task 6: Final Cleanup and Architecture Audit

**Files:**
- Modify: any frontend files still importing from old paths.
- Modify: `docs/superpowers/plans/2026-06-28-frontend-fsd-refactor.md` only if execution discovers a required correction.

- [ ] **Step 1: Verify old directories are gone**

Run:

```bash
test ! -d frontend/src/views
test ! -d frontend/src/components
test ! -d frontend/src/api
test ! -d frontend/src/stores
test ! -d frontend/src/composables
test ! -d frontend/src/utils
test ! -d frontend/src/router
```

Expected: all commands exit with status 0.

- [ ] **Step 2: Verify no old import paths remain**

Run:

```bash
cd frontend
rg "@/views|@/components|@/api|@/stores|@/composables|@/utils|@/router" src
```

Expected: no output.

- [ ] **Step 3: Verify router imports pages only**

Run:

```bash
cd frontend
rg "^import .* from '@/((?!pages).)*'" src/app/router/index.ts
```

Expected: no output.

- [ ] **Step 4: Verify shared has no business imports**

Run:

```bash
cd frontend
rg "@/app|@/pages|@/widgets|@/features|@/entities" src/shared
```

Expected: no output.

- [ ] **Step 5: Verify entities do not import upper layers**

Run:

```bash
cd frontend
rg "@/app|@/pages|@/widgets|@/features" src/entities
```

Expected: no output.

- [ ] **Step 6: Run final verification**

Run:

```bash
cd frontend
npm test
npm run build
npm run lint
```

Expected: all PASS.

- [ ] **Step 7: Commit final cleanup if needed**

If Step 1-6 required cleanup changes, run:

```bash
git add frontend/src frontend/package.json frontend/package-lock.json frontend/eslint.config.js
git commit -m "refactor(frontend): clean up legacy frontend structure"
```

Expected: commit succeeds if there are cleanup changes. If there are no changes, skip this commit.

## Self-Review Notes

- Spec coverage: directory structure, dependency rules, API/model split, component ownership, shared utilities, npm/GitHub reuse, icon non-goal, tests, build, and acceptance criteria are each covered by tasks.
- Placeholder scan: no deferred tasks remain; any instruction that depends on existing file contents gives the exact source and destination paths.
- Type consistency: shared utility names used later are defined in Task 1; entity import targets used later are created in Task 3; router page imports used later are created in Task 4.
