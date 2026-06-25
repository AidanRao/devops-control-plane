# Service Creation Wizard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the create-service dialog with a four-step standalone page that supports Compose import, live configuration preview, persisted default build branch, and persisted Dockerfile path.

**Architecture:** Extend the existing service domain and API with two backwards-compatible build defaults, then keep all create-page form rules in pure TypeScript helpers. Build a focused `ServiceCreate.vue` orchestration page from small step and preview components while retaining the existing dialog for editing. Verify behavior with backend unit/storage tests, frontend model tests, a production build, and browser walkthroughs.

**Tech Stack:** Python 3.11, FastAPI/Pydantic, SQLAlchemy, unittest, Vue 3 Composition API, Vue Router, Element Plus, TypeScript, Vitest, Vite.

---

## File Structure

### Backend

- Modify `app/deployments/domain.py`: add service-level build defaults.
- Modify `app/deployments/services.py`: normalize and validate the new fields.
- Modify `app/deployments/repositories.py`: persist and restore the new fields.
- Modify `app/deployments/runner.py`: use the stored Dockerfile path in `docker build`.
- Modify `app/schemas/rest.py`: expose the fields in service request/response models.
- Modify `app/api/routes.py`: map the fields into `ServiceView`.
- Modify `app/db/schema.py`: define the new service columns.
- Modify `app/db/session.py`: add missing columns to existing databases at startup.
- Modify `tests/test_deployments.py`: cover defaults, persistence, validation, and build command generation.
- Modify `tests/test_postgres_storage.py`: cover SQL persistence and schema compatibility.

### Frontend

- Modify `frontend/src/api/deployments.ts`: add new service payload/view fields.
- Modify `frontend/src/features/services/config/model/serviceConfigForm.ts`: add fields and preserve existing dialog compatibility.
- Create `frontend/src/features/services/create/model/serviceCreateWizard.ts`: step validation, error-step selection, build-branch selection, summary, and Compose preview.
- Create `frontend/src/features/services/create/model/serviceCreateWizard.test.ts`: pure model tests.
- Create `frontend/src/features/services/create/components/ServiceCreateSteps.vue`: four-step progress indicator.
- Create `frontend/src/features/services/create/components/ServiceBasicStep.vue`: step-one inputs.
- Create `frontend/src/features/services/create/components/ServiceBuildStep.vue`: step-two inputs and build toggle.
- Create `frontend/src/features/services/create/components/ServiceRuntimeStep.vue`: dynamic runtime configuration.
- Create `frontend/src/features/services/create/components/ServiceReviewStep.vue`: final grouped confirmation.
- Create `frontend/src/features/services/create/components/ServiceCreatePreview.vue`: persistent summary and YAML preview.
- Create `frontend/src/features/services/create/styles/serviceCreate.css`: responsive page styles.
- Create `frontend/src/views/ServiceCreate.vue`: loading, import, navigation, and submission orchestration.
- Modify `frontend/src/router/index.ts`: register the create route before the service-detail route.
- Modify `frontend/src/views/ProjectDetail.vue`: replace dialog state with route navigation.
- Modify `frontend/src/views/ServiceDetail.vue`: initialize manual builds from the persisted default branch.

## Task 1: Persist Service Build Defaults

**Files:**
- Modify: `tests/test_deployments.py`
- Modify: `tests/test_postgres_storage.py`
- Modify: `app/deployments/domain.py`
- Modify: `app/deployments/services.py`
- Modify: `app/deployments/repositories.py`
- Modify: `app/schemas/rest.py`
- Modify: `app/api/routes.py`
- Modify: `app/db/schema.py`
- Modify: `app/db/session.py`

- [ ] **Step 1: Write failing service-domain tests**

Extend `test_service_persists_manual_build_config` in `tests/test_deployments.py`:

```python
service = self.service_service.create_service(
    project_id=project.id,
    name="api",
    default_agent_id="agent-1",
    container_name="billing-api",
    image_repository_id=self.image_repository.id,
    build_enabled=True,
    build_agent_id="agent-1",
    git_repository="git@example.com:billing/api.git",
    default_git_branch="release/2026.06",
    dockerfile_path="docker/api.Dockerfile",
    build_context_dir="services/api",
)
reloaded = self.service_repo.get_service(service.id)

self.assertEqual(reloaded.default_git_branch, "release/2026.06")
self.assertEqual(reloaded.dockerfile_path, "docker/api.Dockerfile")
```

Add a defaults test:

```python
def test_service_build_defaults_are_backwards_compatible(self) -> None:
    _, service = self.create_service()

    self.assertEqual(service.default_git_branch, "main")
    self.assertEqual(service.dockerfile_path, "Dockerfile")
```

- [ ] **Step 2: Run the focused tests and verify RED**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_deployments.DeploymentServiceTests.test_service_persists_manual_build_config \
  tests.test_deployments.DeploymentServiceTests.test_service_build_defaults_are_backwards_compatible -v
```

Expected: failures because `DockerService` has no `default_git_branch` or `dockerfile_path`.

- [ ] **Step 3: Add domain, validation, schema, and API fields**

Add to `DockerService` after `git_repository`:

```python
default_git_branch: str = "main"
dockerfile_path: str = "Dockerfile"
build_context_dir: str = "."
```

Construct and normalize them in `ServiceService`:

```python
default_git_branch=str(values.get("default_git_branch") or "main").strip() or "main",
dockerfile_path=str(values.get("dockerfile_path") or "Dockerfile").strip() or "Dockerfile",
```

```python
service.default_git_branch = service.default_git_branch.strip() or "main"
service.dockerfile_path = service.dockerfile_path.strip() or "Dockerfile"
```

Require both when build is enabled:

```python
if not service.default_git_branch:
    raise ValueError("default git branch is required")
if not service.dockerfile_path:
    raise ValueError("dockerfile path is required")
```

Add to `ServicePayload`:

```python
default_git_branch: str = Field(default="main", max_length=300)
dockerfile_path: str = Field(default="Dockerfile", max_length=1000)
```

Map both fields in `_service_view`.

- [ ] **Step 4: Add SQL columns, repository mappings, and startup compatibility**

Add columns in `app/db/schema.py`:

```python
Column("default_git_branch", String(300), nullable=False, default="main"),
Column("dockerfile_path", Text, nullable=False, default="Dockerfile"),
```

Include the fields in `PostgresServiceRepository.save_service()` and `_service()`:

```python
"default_git_branch": service.default_git_branch,
"dockerfile_path": service.dockerfile_path,
```

```python
default_git_branch=row.get("default_git_branch") or "main",
dockerfile_path=row.get("dockerfile_path") or "Dockerfile",
```

Add a small compatibility helper in `app/db/session.py`:

```python
from sqlalchemy import inspect, text


def ensure_service_build_columns(target_engine) -> None:
    inspector = inspect(target_engine)
    if "services" not in inspector.get_table_names():
        return
    existing = {column["name"] for column in inspector.get_columns("services")}
    statements = []
    if "default_git_branch" not in existing:
        statements.append(
            "ALTER TABLE services ADD COLUMN default_git_branch VARCHAR(300) NOT NULL DEFAULT 'main'"
        )
    if "dockerfile_path" not in existing:
        statements.append(
            "ALTER TABLE services ADD COLUMN dockerfile_path TEXT NOT NULL DEFAULT 'Dockerfile'"
        )
    with target_engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))


def init_database() -> None:
    metadata.create_all(engine)
    ensure_service_build_columns(engine)
```

- [ ] **Step 5: Add PostgreSQL repository and compatibility tests**

In `tests/test_postgres_storage.py`, include custom values when creating the buildable service and assert:

```python
reloaded_service = service_repo.get_service(service.id)
self.assertEqual(reloaded_service.default_git_branch, "release/2026.06")
self.assertEqual(reloaded_service.dockerfile_path, "docker/api.Dockerfile")
```

Add a compatibility test using a temporary legacy `services` table, then call `ensure_service_build_columns(engine)` and inspect the columns:

```python
def test_database_init_adds_service_build_default_columns(self) -> None:
    from sqlalchemy import create_engine, inspect, text
    from app.db.session import ensure_service_build_columns

    engine = create_engine("sqlite:///:memory:", future=True)
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE services (id VARCHAR(64) PRIMARY KEY, name VARCHAR(100) NOT NULL)"
        ))

    ensure_service_build_columns(engine)

    columns = {item["name"] for item in inspect(engine).get_columns("services")}
    self.assertIn("default_git_branch", columns)
    self.assertIn("dockerfile_path", columns)
```

- [ ] **Step 6: Run backend persistence tests and verify GREEN**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_deployments.DeploymentServiceTests.test_service_persists_manual_build_config \
  tests.test_deployments.DeploymentServiceTests.test_service_build_defaults_are_backwards_compatible \
  tests.test_postgres_storage.PostgresStorageTests.test_deployment_repositories_persist_project_service_and_steps \
  tests.test_postgres_storage.PostgresStorageTests.test_database_init_adds_service_build_default_columns -v
```

Expected: all four tests pass.

- [ ] **Step 7: Commit the backend model slice**

```bash
git add app/deployments/domain.py app/deployments/services.py \
  app/deployments/repositories.py app/schemas/rest.py app/api/routes.py \
  app/db/schema.py app/db/session.py tests/test_deployments.py \
  tests/test_postgres_storage.py
git commit -m "feat: persist service build defaults"
```

## Task 2: Use the Dockerfile Path During Image Builds

**Files:**
- Modify: `tests/test_deployments.py`
- Modify: `app/deployments/runner.py`

- [ ] **Step 1: Change the image-build command expectation**

Update `test_successful_image_build_records_git_docker_and_push_steps` so the helper service uses:

```python
default_git_branch="release/2026.06",
dockerfile_path="docker/api.Dockerfile",
```

Expect:

```python
self.assertEqual(
    self.executor.commands[4],
    "cd $HOME/.devops-control-plane/builds/"
    f"{service.id}/repo && docker build -f docker/api.Dockerfile -t "
    "registry.example.com/billing/api:20260621 services/api",
)
```

Add a quoting case:

```python
async def test_image_build_quotes_dockerfile_path(self) -> None:
    project, service = self.create_buildable_service()
    service.dockerfile_path = "docker files/API.Dockerfile"
    self.service_repo.save_service(service)
    self.executor.results = [FakeCommandResult(0, "", "")] * 6

    build = self.image_build_service.start_build(project.id, service.id, "main", "latest")
    await self.image_build_service.run_build_job(build.id)

    self.assertIn("-f 'docker files/API.Dockerfile'", self.executor.commands[4])
```

- [ ] **Step 2: Run the two tests and verify RED**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_deployments.DeploymentServiceTests.test_successful_image_build_records_git_docker_and_push_steps \
  tests.test_deployments.DeploymentServiceTests.test_image_build_quotes_dockerfile_path -v
```

Expected: command assertions fail because `docker build` does not include `-f`.

- [ ] **Step 3: Add `-f` to the build command**

Change the build command in `DockerImageBuildRunner.run()`:

```python
(
    "Build image",
    "cd {repo} && docker build -f {dockerfile} -t {image} {context}".format(
        repo=repo_dir,
        dockerfile=shlex.quote(service.dockerfile_path),
        image=shlex.quote(build.resolved_image),
        context=shlex.quote(build.build_context_dir),
    ),
),
```

- [ ] **Step 4: Run the tests and verify GREEN**

Run the command from Step 2.

Expected: both tests pass.

- [ ] **Step 5: Commit**

```bash
git add app/deployments/runner.py tests/test_deployments.py
git commit -m "feat: support custom Dockerfile paths"
```

## Task 3: Extend the Frontend Form Model and Add Wizard Logic

**Files:**
- Modify: `frontend/src/api/deployments.ts`
- Modify: `frontend/src/features/services/config/model/serviceConfigForm.ts`
- Create: `frontend/src/features/services/create/model/serviceCreateWizard.ts`
- Create: `frontend/src/features/services/create/model/serviceCreateWizard.test.ts`

- [ ] **Step 1: Write failing form and wizard tests**

Create `serviceCreateWizard.test.ts` with:

```typescript
import { describe, expect, it } from 'vitest'
import { createServiceConfigForm, serviceConfigFormToPayload } from '@/features/services/config/model/serviceConfigForm'
import {
  buildComposePreview,
  firstInvalidStep,
  resolveBuildBranch,
  validateWizardStep,
} from './serviceCreateWizard'

describe('service creation wizard', () => {
  it('uses persisted build defaults in the payload', () => {
    const form = createServiceConfigForm()
    Object.assign(form, {
      name: 'api',
      containerName: 'billing-api',
      defaultAgentId: 'agent-1',
      imageRepositoryId: 'repo-1',
      buildEnabled: true,
      buildAgentId: 'agent-1',
      gitRepository: 'git@example.com:billing/api.git',
      defaultGitBranch: 'release/2026.06',
      dockerfilePath: 'docker/api.Dockerfile',
    })

    expect(serviceConfigFormToPayload(form)).toMatchObject({
      default_git_branch: 'release/2026.06',
      dockerfile_path: 'docker/api.Dockerfile',
    })
  })

  it('validates each step independently', () => {
    const form = createServiceConfigForm()
    expect(validateWizardStep(form, 0)).toBe('请填写服务名称')
    form.name = 'api'
    form.containerName = 'billing-api'
    form.defaultAgentId = 'agent-1'
    form.imageRepositoryId = 'repo-1'
    expect(validateWizardStep(form, 0)).toBe('')
  })

  it('returns the earliest invalid step', () => {
    const form = createServiceConfigForm()
    expect(firstInvalidStep(form)).toBe(0)
  })

  it('prefers the configured build branch when available', () => {
    expect(resolveBuildBranch(['main', 'release'], 'release')).toBe('release')
    expect(resolveBuildBranch(['main'], 'release')).toBe('main')
    expect(resolveBuildBranch([], 'release')).toBe('')
  })

  it('renders live compose content from non-empty rows', () => {
    const form = createServiceConfigForm()
    Object.assign(form, {
      name: 'api',
      containerName: 'billing-api',
      imageRepositoryName: 'registry.example.com/billing/api',
      network: 'backend',
    })
    form.ports.push({ id: 1, host: '8080', container: '80' })

    expect(buildComposePreview(form)).toContain('api:')
    expect(buildComposePreview(form)).toContain('registry.example.com/billing/api:latest')
    expect(buildComposePreview(form)).toContain('- \"8080:80\"')
  })
})
```

- [ ] **Step 2: Run the test and verify RED**

Run:

```bash
cd frontend
npm test -- src/features/services/create/model/serviceCreateWizard.test.ts
```

Expected: module and field-not-found failures.

- [ ] **Step 3: Extend API and form types**

Add to `DockerService` and `ServicePayload`:

```typescript
default_git_branch: string
dockerfile_path: string
```

Add to `ServiceConfigForm`:

```typescript
imageRepositoryName: string
defaultGitBranch: string
dockerfilePath: string
```

Use defaults:

```typescript
imageRepositoryName: '',
defaultGitBranch: 'main',
dockerfilePath: 'Dockerfile',
```

Map source values:

```typescript
imageRepositoryName: 'image_repository' in (config ?? {}) ? config?.image_repository ?? '' : '',
defaultGitBranch: config?.default_git_branch ?? 'main',
dockerfilePath: config?.dockerfile_path ?? 'Dockerfile',
```

Add payload fields:

```typescript
default_git_branch: form.buildEnabled ? form.defaultGitBranch.trim() || 'main' : 'main',
dockerfile_path: form.buildEnabled ? form.dockerfilePath.trim() || 'Dockerfile' : 'Dockerfile',
```

Extend build validation to require the two fields.

- [ ] **Step 4: Implement pure wizard functions**

Create `serviceCreateWizard.ts` exporting:

```typescript
import type { ServiceConfigForm } from '@/features/services/config/model/serviceConfigForm'

export const SERVICE_CREATE_STEPS = ['基础信息', '镜像构建', '运行配置', '预览并创建'] as const

export function validateWizardStep(form: ServiceConfigForm, step: number): string {
  if (step === 0) {
    if (!form.name.trim()) return '请填写服务名称'
    if (!form.containerName.trim()) return '请填写容器名称'
    if (!form.defaultAgentId.trim()) return '请选择默认 Agent'
    if (!form.imageRepositoryId.trim()) return '请选择镜像仓库'
  }
  if (step === 1 && form.buildEnabled) {
    if (!form.buildAgentId.trim()) return '请选择构建 Agent'
    if (!form.gitRepository.trim()) return '请填写 Git 仓库'
    if (!form.defaultGitBranch.trim()) return '请填写默认分支 / Tag'
    if (!form.dockerfilePath.trim()) return '请填写 Dockerfile 路径'
    if (!form.buildContextDir.trim()) return '请填写构建上下文'
  }
  if (step === 2) {
    for (const row of form.ports) {
      if (!!row.host.trim() !== !!row.container.trim()) return '端口映射需要同时填写主机端口和容器端口'
    }
    for (const row of form.env) {
      if (!row.key.trim() && row.value.trim()) return '环境变量名称不能为空'
    }
    for (const row of form.volumes) {
      if (!!row.source.trim() !== !!row.target.trim()) return '卷挂载需要同时填写来源路径和容器路径'
    }
  }
  return ''
}

export function firstInvalidStep(form: ServiceConfigForm): number {
  for (let step = 0; step < 3; step += 1) {
    if (validateWizardStep(form, step)) return step
  }
  return -1
}

export function resolveBuildBranch(branches: string[], configured: string): string {
  if (branches.includes(configured)) return configured
  return branches[0] ?? ''
}
```

Implement `buildComposePreview(form)` with deterministic two-space YAML indentation, JSON-quoted scalar values, omission of empty `ports`, `environment`, `volumes`, and `networks`, and `:latest` appended to `imageRepositoryName`.

- [ ] **Step 5: Run frontend model tests and verify GREEN**

Run:

```bash
cd frontend
npm test -- src/features/services/create/model/serviceCreateWizard.test.ts
```

Expected: all tests pass.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/api/deployments.ts \
  frontend/src/features/services/config/model/serviceConfigForm.ts \
  frontend/src/features/services/create/model/serviceCreateWizard.ts \
  frontend/src/features/services/create/model/serviceCreateWizard.test.ts
git commit -m "feat: add service creation wizard model"
```

## Task 4: Build the Wizard Step Components

**Files:**
- Create: `frontend/src/features/services/create/components/ServiceCreateSteps.vue`
- Create: `frontend/src/features/services/create/components/ServiceBasicStep.vue`
- Create: `frontend/src/features/services/create/components/ServiceBuildStep.vue`
- Create: `frontend/src/features/services/create/components/ServiceRuntimeStep.vue`
- Create: `frontend/src/features/services/create/components/ServiceReviewStep.vue`
- Create: `frontend/src/features/services/create/components/ServiceCreatePreview.vue`

- [ ] **Step 1: Create the progress component**

`ServiceCreateSteps.vue` accepts `active: number` and renders `SERVICE_CREATE_STEPS`. Completed steps use a check icon; the active step uses the primary color; future steps use neutral borders. Emit `select` only for completed steps so users can go back without bypassing validation.

Core interface:

```typescript
defineProps<{ active: number }>()
const emit = defineEmits<{ select: [step: number] }>()
```

- [ ] **Step 2: Create the basic-information component**

`ServiceBasicStep.vue` accepts the reactive form, agents, and repositories:

```typescript
defineProps<{
  form: ServiceConfigForm
  agents: AgentInfo[]
  repositories: ImageRepository[]
  disabled: boolean
}>()
```

Render labeled Element Plus controls for service name, container name, default Agent, and image repository. When a repository is selected, set both `form.imageRepositoryId` and `form.imageRepositoryName`.

- [ ] **Step 3: Create the build component**

`ServiceBuildStep.vue` renders an enable switch. When enabled, show build Agent, Git repository, default branch / Tag, Dockerfile path, and build context directory. Keep values when the switch is disabled so toggling back on does not discard user input.

- [ ] **Step 4: Create the runtime component**

`ServiceRuntimeStep.vue` owns only presentation and emits add/remove actions:

```typescript
defineProps<{ form: ServiceConfigForm; disabled: boolean }>()
const emit = defineEmits<{
  addPort: []
  removePort: [id: number]
  addEnv: []
  removeEnv: [id: number]
  addVolume: []
  removeVolume: [id: number]
}>()
```

Render the existing port, environment, volume, network, restart, and health-check fields with visible labels and responsive table rows.

- [ ] **Step 5: Create review and preview components**

`ServiceReviewStep.vue` renders read-only grouped descriptions from `form`.

`ServiceCreatePreview.vue` accepts:

```typescript
defineProps<{
  form: ServiceConfigForm
  compose: string
  agentName: string
}>()
```

Render the persistent summary and `<pre><code>{{ compose }}</code></pre>`, plus a copy button using `navigator.clipboard.writeText`.

- [ ] **Step 6: Run TypeScript validation**

Run:

```bash
cd frontend
npx vue-tsc --noEmit
```

Expected: exit code 0.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/features/services/create/components
git commit -m "feat: add service wizard components"
```

## Task 5: Assemble the Standalone Create Page

**Files:**
- Create: `frontend/src/views/ServiceCreate.vue`
- Create: `frontend/src/features/services/create/styles/serviceCreate.css`

- [ ] **Step 1: Implement page state and loading**

In `ServiceCreate.vue`, load project, agents, and image repositories in parallel. Initialize both default Agent fields from the first Agent.

Required state:

```typescript
const activeStep = ref(0)
const project = ref<Project | null>(null)
const agents = ref<AgentInfo[]>([])
const repositories = ref<ImageRepository[]>([])
const loading = ref(false)
const saving = ref(false)
const importingCompose = ref(false)
const composeFileName = ref('')
const form = reactive(createServiceConfigForm())
```

- [ ] **Step 2: Implement Compose import without partial mutation**

Read the file, await `parseComposeServiceConfig`, create a temporary normalized form with `serviceConfigToForm`, set `imageRepositoryName` by matching the parsed repository ID, then call `applyServiceConfigForm` only after parsing succeeds. Reset `activeStep` to `0`; on failure leave `form` unchanged.

- [ ] **Step 3: Implement navigation and submission**

Use:

```typescript
function nextStep() {
  const message = validateWizardStep(form, activeStep.value)
  if (message) {
    ElMessage.warning(message)
    return
  }
  activeStep.value += 1
}

async function submit() {
  const invalidStep = firstInvalidStep(form)
  if (invalidStep >= 0) {
    activeStep.value = invalidStep
    ElMessage.warning(validateWizardStep(form, invalidStep))
    return
  }
  saving.value = true
  try {
    const service = await createService(props.projectId, serviceConfigFormToPayload(form))
    await router.push({
      name: 'service-detail',
      params: { projectId: props.projectId, serviceId: service.id },
    })
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '创建服务失败')
  } finally {
    saving.value = false
  }
}
```

- [ ] **Step 4: Build the page template**

Render:

- Header with title, subtitle, project name, hidden file input, and Compose import button.
- `ServiceCreateSteps`.
- Left card switching among four step components.
- Right `ServiceCreatePreview` for every step.
- Footer buttons: cancel, previous, disabled draft button inside an `ElTooltip`, next, and create.
- Disable navigation/import while `saving`.

- [ ] **Step 5: Add responsive styling**

In `serviceCreate.css`:

```css
.service-create-layout {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(300px, 1fr);
  gap: 18px;
  align-items: start;
}

.service-create-preview {
  position: sticky;
  top: 18px;
}

@media (max-width: 980px) {
  .service-create-layout {
    grid-template-columns: 1fr;
  }
  .service-create-preview {
    position: static;
  }
}
```

Add card, field-grid, dynamic-row, YAML, footer, and mobile styles matching the project palette and the supplied design.

- [ ] **Step 6: Run model tests and TypeScript validation**

Run:

```bash
cd frontend
npm test -- src/features/services/create/model/serviceCreateWizard.test.ts
npx vue-tsc --noEmit
```

Expected: both commands exit 0.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/views/ServiceCreate.vue \
  frontend/src/features/services/create/styles/serviceCreate.css
git commit -m "feat: add standalone service creation page"
```

## Task 6: Route New-Service Entry and Preserve the Existing Editor

**Files:**
- Modify: `frontend/src/router/index.ts`
- Modify: `frontend/src/views/ProjectDetail.vue`

- [ ] **Step 1: Register the create route**

Import `ServiceCreate` and add this route before `service-detail`:

```typescript
{
  path: '/projects/:projectId/services/new',
  name: 'service-create',
  component: ServiceCreate,
  props: true,
},
```

Putting it before `:serviceId` prevents `new` from being interpreted as a service ID.

- [ ] **Step 2: Replace the project-page dialog flow**

Remove `ServiceConfigDialog`, create-service API imports, Agent loading, dialog state, and submission handlers from `ProjectDetail.vue`.

Replace `openCreateDialog` with:

```typescript
function openCreatePage() {
  router.push({ name: 'service-create', params: { projectId: props.projectId } })
}
```

Bind the button to `openCreatePage` and delete the dialog template.

- [ ] **Step 3: Run the production build**

Run:

```bash
cd frontend
npm run build
```

Expected: `vue-tsc --noEmit` and Vite both complete with exit code 0.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/router/index.ts frontend/src/views/ProjectDetail.vue
git commit -m "feat: route service creation to wizard"
```

## Task 7: Preselect the Persisted Default Branch

**Files:**
- Modify: `frontend/src/features/services/create/model/serviceCreateWizard.test.ts`
- Modify: `frontend/src/views/ServiceDetail.vue`

- [ ] **Step 1: Add branch-selection regression cases**

Keep the `resolveBuildBranch` cases from Task 3 and add:

```typescript
expect(resolveBuildBranch(['release', 'main'], 'main')).toBe('main')
expect(resolveBuildBranch(['release'], 'main')).toBe('release')
```

- [ ] **Step 2: Run the test**

Run:

```bash
cd frontend
npm test -- src/features/services/create/model/serviceCreateWizard.test.ts
```

Expected: pass, establishing the selection contract before wiring the view.

- [ ] **Step 3: Wire the service detail page**

Import `resolveBuildBranch`. After assigning `service.value` in `load()`, initialize:

```typescript
buildBranch.value = serviceData.default_git_branch || 'main'
```

Replace branch fallback logic with:

```typescript
buildBranch.value = resolveBuildBranch(
  imageBuildBranches.value,
  service.value?.default_git_branch || buildBranch.value,
)
```

This preserves the configured branch when present and falls back to the first remote branch when absent.

- [ ] **Step 4: Run frontend tests and build**

Run:

```bash
cd frontend
npm test
npm run build
```

Expected: all Vitest tests pass and the build exits 0.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/views/ServiceDetail.vue \
  frontend/src/features/services/create/model/serviceCreateWizard.test.ts
git commit -m "feat: preselect default image build branch"
```

## Task 8: Full Verification and Browser QA

**Files:**
- Review all files changed by Tasks 1–7.

- [ ] **Step 1: Run focused backend suites**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_deployments \
  tests.test_postgres_storage -v
```

Expected: all tests pass with zero failures and errors.

- [ ] **Step 2: Run all frontend tests and production build**

Run:

```bash
cd frontend
npm test
npm run build
```

Expected: all tests pass and build exits 0.

- [ ] **Step 3: Start the backend and frontend**

Use two terminals:

```bash
conda run -n devops-control-plane uvicorn app.main:app --host 127.0.0.1 --port 8002
```

```bash
cd frontend
npm run dev
```

Expected: API listens on port 8002 and Vite on port 5173.

- [ ] **Step 4: Verify the desktop flow in the in-app browser**

At `http://127.0.0.1:5173/ui/projects/<project-id>` verify:

1. “新建服务” navigates to `/services/new`.
2. Four steps render and cannot advance past invalid required fields.
3. Compose import remains in the upper-right and fills the form.
4. The right summary and Compose preview update on every step.
5. Build fields appear only when enabled.
6. Draft is disabled and shows “暂未开放”.
7. Previous/completed-step navigation preserves form values.
8. Creation submits once and navigates to service detail.

- [ ] **Step 5: Verify responsive layout**

Set a viewport below 980px and verify:

- The two columns collapse to one.
- Preview follows the current-step form.
- Dynamic rows remain usable without horizontal clipping.
- Footer buttons wrap without overlap.

- [ ] **Step 6: Inspect the final diff**

Run:

```bash
git status --short
git diff --check
git diff --stat HEAD~7..HEAD
```

Expected: no whitespace errors; only intended files are included in feature commits. Existing unrelated user changes remain untouched.

- [ ] **Step 7: Request code review**

Use `superpowers:requesting-code-review` with the design document, this plan, the base SHA before Task 1, and the final HEAD SHA. Fix all Critical and Important findings, then rerun Steps 1–2.
