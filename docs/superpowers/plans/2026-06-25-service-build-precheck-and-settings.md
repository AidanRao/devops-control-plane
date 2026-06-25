# Service Build Precheck and Settings Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Require a successful ordered build precheck before leaving the service creation build step, while persisting multi-platform and timeout settings that control later image builds.

**Architecture:** Add persisted build settings and image-build snapshots to the existing deployment domain, then add an in-memory asynchronous precheck service that executes ordered commands through the existing Agent command executor. Keep the navigation gate in pure frontend model functions, with `ServiceCreate.vue` owning polling and invalidation while a focused component only renders progress.

**Tech Stack:** Python 3.11, FastAPI, Pydantic, SQLAlchemy, asyncio, Vue 3, TypeScript, Element Plus, Axios, Vitest.

---

## File Structure

### Backend

- Create `app/deployments/prechecks.py`
  - Precheck request value object, task/group/item state, in-memory store, ordered runner, and service facade.
- Modify `app/deployments/domain.py`
  - Persisted service build settings and immutable image-build setting snapshots.
- Modify `app/deployments/services.py`
  - Normalize and validate service build settings; copy them into new image-build records.
- Modify `app/deployments/runner.py`
  - Select `docker build` or `docker buildx build --push`, apply configured build timeout, and add a skipped push step for multi-platform builds.
- Modify `app/deployments/repositories.py`
  - Read and write new service and image-build fields.
- Modify `app/db/schema.py`
  - Add service configuration and image-build snapshot columns.
- Modify `app/db/session.py`
  - Upgrade existing databases with compatible defaults.
- Modify `app/schemas/rest.py`
  - Add service fields, image-build fields, and precheck request/response schemas.
- Modify `app/deployments/wiring.py`
  - Wire the precheck service to Agent existence/online callbacks and `AgentCommandExecutor`.
- Modify `app/deployments/__init__.py`
  - Export the wired precheck service.
- Modify `app/api/routes.py`
  - Add start/get precheck endpoints and map new service/build fields.
- Modify `tests/test_deployments.py`
  - Domain, runner, validation, snapshot, and ordered precheck tests.
- Modify `tests/test_postgres_storage.py`
  - PostgreSQL-compatible persistence and schema-upgrade tests.
- Create `tests/test_service_build_prechecks.py`
  - Focused REST endpoint and precheck service tests.

### Frontend

- Create `frontend/src/api/serviceBuildPrechecks.ts`
  - Start/get API calls and wire response types.
- Create `frontend/src/features/services/create/model/serviceBuildPrecheck.ts`
  - Stable snapshot generation, invalidation, initial display state, and navigation gate.
- Create `frontend/src/features/services/create/model/serviceBuildPrecheck.test.ts`
  - Pure state-machine and navigation tests.
- Create `frontend/src/features/services/create/components/ServiceBuildPrecheck.vue`
  - Render the ordered groups, statuses, messages, and check button.
- Modify `frontend/src/api/deployments.ts`
  - Add persisted service and image-build setting fields.
- Modify `frontend/src/features/services/config/model/serviceConfigForm.ts`
  - Add defaults, conversion, payload normalization, and validation.
- Modify `frontend/src/features/services/create/model/serviceCreateWizard.ts`
  - Validate build platforms and timeout.
- Modify `frontend/src/features/services/create/model/serviceCreateWizard.test.ts`
  - Test defaults, payloads, supported platforms, and timeout boundaries.
- Modify `frontend/src/features/services/create/components/ServiceBuildStep.vue`
  - Add build settings and embed the precheck display.
- Modify `frontend/src/features/services/create/components/ServiceReviewStep.vue`
  - Show platforms and timeout.
- Modify `frontend/src/views/ServiceCreate.vue`
  - Own start/poll/cleanup/invalidation and enforce the step gate.
- Modify `frontend/src/components/service-config/BuildSection.vue`
  - Display and edit the persisted build settings for existing services.
- Modify `frontend/src/features/services/create/styles/serviceCreate.css`
  - Style build settings and precheck status rows responsively.

## Task 1: Persist Service Build Settings and Build Snapshots

**Files:**
- Modify: `tests/test_deployments.py`
- Modify: `tests/test_postgres_storage.py`
- Modify: `app/deployments/domain.py`
- Modify: `app/deployments/services.py`
- Modify: `app/deployments/repositories.py`
- Modify: `app/db/schema.py`
- Modify: `app/db/session.py`

- [ ] **Step 1: Write failing service persistence and validation tests**

Add to `DeploymentServiceTests` in `tests/test_deployments.py`:

```python
def test_service_persists_multi_platform_build_settings(self) -> None:
    project = self.project_service.create_project("Billing")
    service = self.service_service.create_service(
        project_id=project.id,
        name="api",
        default_agent_id="agent-1",
        container_name="billing-api",
        image_repository_id=self.image_repository.id,
        build_enabled=True,
        build_agent_id="agent-1",
        git_repository="git@example.com:billing/api.git",
        multi_platform_build_enabled=True,
        build_platforms=["linux/amd64", "linux/arm64"],
        build_timeout_minutes=60,
    )

    reloaded = self.service_repo.get_service(service.id)

    self.assertTrue(reloaded.multi_platform_build_enabled)
    self.assertEqual(reloaded.build_platforms, ["linux/amd64", "linux/arm64"])
    self.assertEqual(reloaded.build_timeout_minutes, 60)

def test_service_rejects_invalid_build_settings(self) -> None:
    project = self.project_service.create_project("Billing")
    base = dict(
        project_id=project.id,
        name="api",
        default_agent_id="agent-1",
        container_name="billing-api",
        image_repository_id=self.image_repository.id,
        build_enabled=True,
        build_agent_id="agent-1",
        git_repository="git@example.com:billing/api.git",
    )

    with self.assertRaisesRegex(ValueError, "at least one build platform"):
        self.service_service.create_service(
            **base,
            multi_platform_build_enabled=True,
            build_platforms=[],
        )
    with self.assertRaisesRegex(ValueError, "unsupported build platform"):
        self.service_service.create_service(
            **base,
            multi_platform_build_enabled=True,
            build_platforms=["linux/riscv64"],
        )
    with self.assertRaisesRegex(ValueError, "between 1 and 60"):
        self.service_service.create_service(**base, build_timeout_minutes=61)

def test_service_build_setting_defaults_are_backwards_compatible(self) -> None:
    _, service = self.create_service()

    self.assertFalse(service.multi_platform_build_enabled)
    self.assertEqual(service.build_platforms, [])
    self.assertEqual(service.build_timeout_minutes, 10)
```

Extend `test_database_init_adds_service_build_default_columns` in `tests/test_postgres_storage.py`:

```python
with engine.begin() as connection:
    connection.execute(text(
        "CREATE TABLE image_builds ("
        "id VARCHAR(64) PRIMARY KEY"
        ")"
    ))

ensure_build_columns(engine)

columns = {item["name"] for item in inspect(engine).get_columns("services")}
self.assertIn("multi_platform_build_enabled", columns)
self.assertIn("build_platforms", columns)
self.assertIn("build_timeout_minutes", columns)

build_columns = {item["name"] for item in inspect(engine).get_columns("image_builds")}
self.assertIn("multi_platform_build_enabled", build_columns)
self.assertIn("build_platforms", build_columns)
self.assertIn("build_timeout_minutes", build_columns)
```

- [ ] **Step 2: Run the focused tests and verify RED**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_deployments.DeploymentServiceTests.test_service_persists_multi_platform_build_settings \
  tests.test_deployments.DeploymentServiceTests.test_service_rejects_invalid_build_settings \
  tests.test_deployments.DeploymentServiceTests.test_service_build_setting_defaults_are_backwards_compatible \
  tests.test_postgres_storage.PostgresStorageTests.test_database_init_adds_service_build_default_columns -v
```

Expected: FAIL because `DockerService` and database tables do not have the new fields.

- [ ] **Step 3: Add domain fields and service normalization**

In `app/deployments/domain.py`, add `SUPPORTED_BUILD_PLATFORMS` after `utcnow`, then add the three service fields after `build_context_dir` and the three image-build snapshot fields after `resolved_image`:

```python
SUPPORTED_BUILD_PLATFORMS = ("linux/amd64", "linux/arm64")

@dataclass
class DockerService:
    multi_platform_build_enabled: bool = False
    build_platforms: List[str] = field(default_factory=list)
    build_timeout_minutes: int = 10

@dataclass
class ImageBuild:
    multi_platform_build_enabled: bool = False
    build_platforms: List[str] = field(default_factory=list)
    build_timeout_minutes: int = 10
```

In `ServiceService.create_service`, populate:

```python
multi_platform_build_enabled=bool(
    values.get("multi_platform_build_enabled") or False
),
build_platforms=list(values.get("build_platforms") or []),
build_timeout_minutes=int(values.get("build_timeout_minutes") or 10),
```

In `update_service`, normalize before `_validate_service`:

```python
service.multi_platform_build_enabled = bool(service.multi_platform_build_enabled)
service.build_platforms = list(dict.fromkeys(service.build_platforms or []))
service.build_timeout_minutes = int(service.build_timeout_minutes or 10)
if not service.multi_platform_build_enabled:
    service.build_platforms = []
```

In `_validate_service`, add:

```python
if not 1 <= service.build_timeout_minutes <= 60:
    raise ValueError("build timeout must be between 1 and 60 minutes")
if service.multi_platform_build_enabled:
    if not service.build_platforms:
        raise ValueError("at least one build platform is required")
    unsupported = [
        platform
        for platform in service.build_platforms
        if platform not in SUPPORTED_BUILD_PLATFORMS
    ]
    if unsupported:
        raise ValueError(f"unsupported build platform: {unsupported[0]}")
else:
    service.build_platforms = []
```

- [ ] **Step 4: Add SQLAlchemy columns, repository mappings, and upgrades**

Add to `services` and `image_builds` in `app/db/schema.py`:

```python
Column("multi_platform_build_enabled", Boolean, nullable=False, default=False),
Column("build_platforms", JSON, nullable=False, default=list),
Column("build_timeout_minutes", Integer, nullable=False, default=10),
```

Add all three fields to `PostgresServiceRepository.save_service` and `_service`.

Extend `ImageBuildRepository.create_build`, `PostgresImageBuildRepository.create_build`, `save_build`, and `_build_with_steps` with:

```python
multi_platform_build_enabled: bool = False,
build_platforms: Optional[List[str]] = None,
build_timeout_minutes: int = 10,
```

Use `list(build_platforms or [])` when constructing the domain object.

Rename `ensure_service_build_columns` to `ensure_build_columns` in `app/db/session.py`, preserve existing additions, and add:

```python
service_additions = {
    "multi_platform_build_enabled":
        "ALTER TABLE services ADD COLUMN multi_platform_build_enabled BOOLEAN NOT NULL DEFAULT FALSE",
    "build_platforms":
        "ALTER TABLE services ADD COLUMN build_platforms JSON NOT NULL DEFAULT '[]'",
    "build_timeout_minutes":
        "ALTER TABLE services ADD COLUMN build_timeout_minutes INTEGER NOT NULL DEFAULT 10",
}
build_additions = {
    "multi_platform_build_enabled":
        "ALTER TABLE image_builds ADD COLUMN multi_platform_build_enabled BOOLEAN NOT NULL DEFAULT FALSE",
    "build_platforms":
        "ALTER TABLE image_builds ADD COLUMN build_platforms JSON NOT NULL DEFAULT '[]'",
    "build_timeout_minutes":
        "ALTER TABLE image_builds ADD COLUMN build_timeout_minutes INTEGER NOT NULL DEFAULT 10",
}
```

Inspect each table independently, execute only missing-column statements, and call `ensure_build_columns(engine)` from `init_database`.

- [ ] **Step 5: Run focused tests and verify GREEN**

Run the Step 2 command.

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add app/deployments/domain.py app/deployments/services.py \
  app/deployments/repositories.py app/db/schema.py app/db/session.py \
  tests/test_deployments.py tests/test_postgres_storage.py
git commit -m "feat: persist service build settings"
```

## Task 2: Apply Settings to Image Builds

**Files:**
- Modify: `tests/test_deployments.py`
- Modify: `app/deployments/services.py`
- Modify: `app/deployments/runner.py`
- Modify: `app/deployments/repositories.py`

- [ ] **Step 1: Write failing build snapshot and command tests**

Add:

```python
async def test_multi_platform_build_uses_buildx_push_and_timeout(self) -> None:
    project, service = self.create_buildable_service()
    service.multi_platform_build_enabled = True
    service.build_platforms = ["linux/amd64", "linux/arm64"]
    service.build_timeout_minutes = 12
    self.service_repo.save_service(service)
    self.executor.results = [FakeCommandResult(0, "", "")] * 5

    build = self.image_build_service.start_build(
        project.id, service.id, "main", "multi"
    )
    self.assertTrue(build.multi_platform_build_enabled)
    self.assertEqual(build.build_platforms, ["linux/amd64", "linux/arm64"])
    self.assertEqual(build.build_timeout_minutes, 12)

    build = await self.image_build_service.run_build_job(build.id)

    self.assertEqual(build.status, "Succeeded")
    self.assertIn(
        "docker buildx build --platform linux/amd64,linux/arm64",
        self.executor.commands[4],
    )
    self.assertIn("--push", self.executor.commands[4])
    self.assertEqual(build.steps[-1].name, "Push image")
    self.assertEqual(build.steps[-1].status, "Skipped")
    self.assertEqual(self.executor.timeouts[4], 12 * 60)

async def test_single_platform_build_uses_configured_timeout(self) -> None:
    project, service = self.create_buildable_service()
    service.build_timeout_minutes = 7
    self.service_repo.save_service(service)
    self.executor.results = [FakeCommandResult(0, "", "")] * 6

    build = self.image_build_service.start_build(
        project.id, service.id, "main", "single"
    )
    await self.image_build_service.run_build_job(build.id)

    self.assertIn("docker build -f", self.executor.commands[4])
    self.assertEqual(self.executor.timeouts[4], 7 * 60)
```

Extend `FakeCommandExecutor`:

```python
self.timeouts: list[int] = []

async def execute(self, agent_id, command, timeout_seconds=30):
    self.commands.append(command)
    self.timeouts.append(timeout_seconds)
    return self.results.pop(0)
```

- [ ] **Step 2: Run tests and verify RED**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_deployments.DeploymentServiceTests.test_multi_platform_build_uses_buildx_push_and_timeout \
  tests.test_deployments.DeploymentServiceTests.test_single_platform_build_uses_configured_timeout -v
```

Expected: FAIL because build snapshots and multi-platform commands are missing.

- [ ] **Step 3: Copy service settings into the image-build record**

In `ImageBuildService.start_build`, pass:

```python
multi_platform_build_enabled=service.multi_platform_build_enabled,
build_platforms=service.build_platforms,
build_timeout_minutes=service.build_timeout_minutes,
```

The runner must read only the `ImageBuild` snapshot for these three values, not the mutable service settings.

- [ ] **Step 4: Select the correct build command and timeout**

In `DockerImageBuildRunner.run`, construct:

```python
if build.multi_platform_build_enabled:
    platforms = ",".join(build.build_platforms)
    build_command = (
        "cd {repo} && docker buildx build --platform {platforms} "
        "-f {dockerfile} -t {image} --push {context}"
    ).format(
        repo=repo_dir,
        platforms=shlex.quote(platforms),
        dockerfile=shlex.quote(service.dockerfile_path),
        image=shlex.quote(build.resolved_image),
        context=shlex.quote(build.build_context_dir),
    )
else:
    build_command = (
        "cd {repo} && docker build -f {dockerfile} -t {image} {context}"
    ).format(
        repo=repo_dir,
        dockerfile=shlex.quote(service.dockerfile_path),
        image=shlex.quote(build.resolved_image),
        context=shlex.quote(build.build_context_dir),
    )
```

Execute preparation/sync/checkout/pull with the current fixed timeout. Execute `Build image` with:

```python
timeout_seconds=build.build_timeout_minutes * 60
```

For multi-platform builds, append:

```python
build.steps.append(ImageBuildStep(
    id=str(uuid.uuid4()),
    build_id=build.id,
    name="Push image",
    status="Skipped",
    started_at=utcnow(),
    finished_at=utcnow(),
))
```

For single-platform builds, retain the real `docker push` step.

- [ ] **Step 5: Run focused and existing image-build tests**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_deployments.DeploymentServiceTests.test_multi_platform_build_uses_buildx_push_and_timeout \
  tests.test_deployments.DeploymentServiceTests.test_single_platform_build_uses_configured_timeout \
  tests.test_deployments.DeploymentServiceTests.test_successful_image_build_records_git_docker_and_push_steps \
  tests.test_deployments.DeploymentServiceTests.test_image_build_quotes_dockerfile_path -v
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add app/deployments/services.py app/deployments/runner.py \
  app/deployments/repositories.py tests/test_deployments.py
git commit -m "feat: apply build settings to image builds"
```

## Task 3: Implement Ordered Build Precheck Domain Logic

**Files:**
- Create: `app/deployments/prechecks.py`
- Create: `tests/test_service_build_prechecks.py`

- [ ] **Step 1: Write failing ordered-runner tests**

Create `tests/test_service_build_prechecks.py` with:

```python
import unittest

from app.deployments.domain import CommandExecutionResult
from app.deployments.prechecks import (
    BuildPrecheckInput,
    BuildPrecheckService,
    InMemoryBuildPrecheckStore,
)


class FakeExecutor:
    def __init__(self, results):
        self.results = list(results)
        self.commands = []

    async def execute(self, agent_id, command, timeout_seconds=30):
        self.commands.append(command)
        return self.results.pop(0)


class BuildPrecheckServiceTests(unittest.IsolatedAsyncioTestCase):
    def request(self, **overrides):
        values = dict(
            agent_id="agent-1",
            git_repository="git@example.com:billing/api.git",
            git_ref="main",
            dockerfile_path="Dockerfile",
            build_context_dir=".",
            multi_platform_enabled=False,
            platforms=[],
        )
        values.update(overrides)
        return BuildPrecheckInput(**values)

    async def test_runs_all_checks_in_fixed_order(self):
        executor = FakeExecutor([
            CommandExecutionResult(0, "Docker version", ""),
            CommandExecutionResult(0, "github.com/docker/buildx", ""),
            CommandExecutionResult(0, "abc refs/heads/main", ""),
            CommandExecutionResult(0, "abc refs/heads/main", ""),
            CommandExecutionResult(0, "", ""),
            CommandExecutionResult(0, "", ""),
            CommandExecutionResult(0, "", ""),
            CommandExecutionResult(0, "", ""),
            CommandExecutionResult(0, "", ""),  # cleanup
        ])
        service = BuildPrecheckService(
            InMemoryBuildPrecheckStore(),
            executor,
            agent_exists=lambda value: value == "agent-1",
            agent_online=lambda value: value == "agent-1",
        )

        task = service.start(self.request())
        task = await service.run(task.id)

        self.assertEqual(task.status, "Succeeded")
        self.assertEqual(
            [item.key for group in task.groups for item in group.items],
            [
                "agent_online", "docker_available", "buildx_available",
                "git_accessible", "git_ref_exists", "git_checkout",
                "dockerfile_exists", "context_directory_exists",
                "dockerfile_context_compatible",
            ],
        )

    async def test_stops_after_failure_and_skips_remaining_items(self):
        executor = FakeExecutor([
            CommandExecutionResult(1, "", "Cannot connect to Docker daemon"),
        ])
        service = BuildPrecheckService(
            InMemoryBuildPrecheckStore(),
            executor,
            agent_exists=lambda value: True,
            agent_online=lambda value: True,
        )

        task = service.start(self.request())
        task = await service.run(task.id)

        statuses = [item.status for group in task.groups for item in group.items]
        self.assertEqual(statuses[0], "Succeeded")
        self.assertEqual(statuses[1], "Failed")
        self.assertEqual(statuses[2:], ["Skipped"] * 7)
        self.assertEqual(len(executor.commands), 1)

    async def test_offline_agent_dispatches_no_commands(self):
        executor = FakeExecutor([])
        service = BuildPrecheckService(
            InMemoryBuildPrecheckStore(),
            executor,
            agent_exists=lambda value: True,
            agent_online=lambda value: False,
        )

        task = await service.run(service.start(self.request()).id)

        self.assertEqual(task.groups[0].items[0].status, "Failed")
        self.assertEqual(executor.commands, [])
```

- [ ] **Step 2: Run tests and verify RED**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_service_build_prechecks -v
```

Expected: ERROR because `app.deployments.prechecks` does not exist.

- [ ] **Step 3: Add precheck state types and in-memory store**

Create `app/deployments/prechecks.py` with these public types:

```python
@dataclass(frozen=True)
class BuildPrecheckInput:
    agent_id: str
    git_repository: str
    git_ref: str
    dockerfile_path: str
    build_context_dir: str
    multi_platform_enabled: bool = False
    platforms: list[str] = field(default_factory=list)

@dataclass
class BuildPrecheckItem:
    key: str
    status: str = "Pending"
    message: str = ""

@dataclass
class BuildPrecheckGroup:
    key: str
    status: str = "Pending"
    items: list[BuildPrecheckItem] = field(default_factory=list)

@dataclass
class BuildPrecheckTask:
    id: str
    input: BuildPrecheckInput
    status: str = "Pending"
    groups: list[BuildPrecheckGroup] = field(default_factory=create_precheck_groups)
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
    finished_at: datetime | None = None
```

`InMemoryBuildPrecheckStore` must expose synchronous `save`, `get`, and `prune` methods, guard its dictionary with `threading.RLock`, and prune completed tasks older than 30 minutes before every read or write.

- [ ] **Step 4: Implement sequential execution and safe command builders**

Implement `BuildPrecheckService.start`, `get`, and `run`.

`start` must:

```python
if not self.agent_exists(request.agent_id):
    raise KeyError("agent not found")
validate_precheck_input(request)
task = BuildPrecheckTask(id=str(uuid.uuid4()), input=request)
self.store.save(task)
return task
```

Reject absolute paths and `..` segments:

```python
def validate_repository_path(value: str, label: str) -> str:
    path = PurePosixPath(value.strip())
    if not value.strip() or path.is_absolute() or ".." in path.parts:
        raise ValueError(f"{label} must stay inside the repository")
    return value.strip()
```

Use a fixed workspace:

```python
workspace = f"$HOME/.devops-control-plane/prechecks/{task.id}"
repo = f"{workspace}/repo"
```

Execute these commands in order:

```python
"docker version"
"docker buildx version"
f"git ls-remote {quote(repository)}"
(
    f"git ls-remote {quote(repository)} "
    f"{quote('refs/heads/' + ref)} {quote('refs/tags/' + ref)}"
)
(
    f"rm -rf {workspace} && mkdir -p {repo} && cd {repo} && "
    f"git init && git remote add origin {quote(repository)} && "
    f"(git fetch --depth 1 origin "
    f"{quote('refs/heads/' + ref)} || git fetch --depth 1 origin "
    f"{quote('refs/tags/' + ref)}) && git checkout --detach FETCH_HEAD"
)
f"cd {repo} && test -f {quote(dockerfile)}"
f"cd {repo} && test -d {quote(context)}"
(
    f"cd {repo} && docker buildx build --check "
    f"{platform_arg}-f {quote(dockerfile)} {quote(context)}"
)
```

When multi-platform is enabled, after `docker buildx version`, execute `docker buildx inspect --bootstrap` within the same `buildx_available` item and parse the `Platforms:` line. Fail unless every requested platform is present.

Always execute cleanup in `finally`:

```python
await self.executor.execute(
    task.input.agent_id,
    f"rm -rf {workspace}",
    timeout_seconds=30,
)
```

Do not expose cleanup as a tenth check item. Limit each failure message to the last 4096 characters of stderr, then stdout, then a stable fallback.

- [ ] **Step 5: Run the precheck tests and verify GREEN**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_service_build_prechecks -v
```

Expected: PASS.

- [ ] **Step 6: Add path, ref, platform, cleanup, and message-limit tests**

Add tests that assert:

```python
with self.assertRaisesRegex(ValueError, "inside the repository"):
    service.start(self.request(dockerfile_path="../Dockerfile"))

with self.assertRaisesRegex(ValueError, "unsupported build platform"):
    service.start(self.request(
        multi_platform_enabled=True,
        platforms=["linux/riscv64"],
    ))

self.assertIn("refs/heads/main", executor.commands[3])
self.assertIn("refs/tags/main", executor.commands[3])
self.assertTrue(executor.commands[-1].startswith("rm -rf "))
self.assertLessEqual(len(task.groups[0].items[1].message), 4096)
```

- [ ] **Step 7: Run all precheck tests**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_service_build_prechecks -v
```

Expected: PASS.

- [ ] **Step 8: Commit**

```bash
git add app/deployments/prechecks.py tests/test_service_build_prechecks.py
git commit -m "feat: add ordered service build prechecks"
```

## Task 4: Expose Build Settings and Prechecks Through REST

**Files:**
- Modify: `app/schemas/rest.py`
- Modify: `app/deployments/wiring.py`
- Modify: `app/deployments/__init__.py`
- Modify: `app/api/routes.py`
- Modify: `tests/test_service_build_prechecks.py`

- [ ] **Step 1: Write failing schema and endpoint tests**

Add to `tests/test_service_build_prechecks.py`:

```python
from unittest.mock import patch
from fastapi import BackgroundTasks
from app.api import routes
from app.schemas.rest import BuildPrecheckRequest

async def test_start_and_get_precheck_endpoints(self):
    fake = FakePrecheckService()
    body = BuildPrecheckRequest(
        agent_id="agent-1",
        git_repository="git@example.com:billing/api.git",
        git_ref="main",
        dockerfile_path="Dockerfile",
        build_context_dir=".",
        multi_platform_enabled=True,
        platforms=["linux/amd64"],
    )
    background = BackgroundTasks()

    with patch.object(routes, "build_precheck_service", fake):
        created = await routes.create_service_build_precheck_endpoint(
            body, background
        )
        fetched = await routes.get_service_build_precheck_endpoint(created.id)

    self.assertEqual(created.status, "Pending")
    self.assertEqual(fetched.groups[0].items[0].key, "agent_online")
    self.assertEqual(len(background.tasks), 1)
```

Also add Pydantic validation assertions that `ServicePayload` rejects timeout `0`/`61`, and that `BuildPrecheckRequest` rejects unsupported platforms and multi-platform requests with an empty platform list.

- [ ] **Step 2: Run tests and verify RED**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_service_build_prechecks -v
```

Expected: FAIL because REST schemas and endpoints are missing.

- [ ] **Step 3: Add REST schemas**

In `ServicePayload`:

```python
multi_platform_build_enabled: bool = False
build_platforms: List[Literal["linux/amd64", "linux/arm64"]] = Field(default_factory=list)
build_timeout_minutes: int = Field(default=10, ge=1, le=60)
```

Add to `ImageBuildView`:

```python
multi_platform_build_enabled: bool = False
build_platforms: List[str] = Field(default_factory=list)
build_timeout_minutes: int = 10
```

Add:

```python
class BuildPrecheckRequest(BaseModel):
    agent_id: str = Field(..., min_length=1, max_length=200)
    git_repository: str = Field(..., min_length=1, max_length=1000)
    git_ref: str = Field(..., min_length=1, max_length=300)
    dockerfile_path: str = Field(..., min_length=1, max_length=1000)
    build_context_dir: str = Field(..., min_length=1, max_length=1000)
    multi_platform_enabled: bool = False
    platforms: List[Literal["linux/amd64", "linux/arm64"]] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_platforms(self):
        if self.multi_platform_enabled and not self.platforms:
            raise ValueError("at least one build platform is required")
        if not self.multi_platform_enabled:
            self.platforms = []
        self.platforms = list(dict.fromkeys(self.platforms))
        return self

class BuildPrecheckItemView(BaseModel):
    key: str
    status: str
    message: str = ""

class BuildPrecheckGroupView(BaseModel):
    key: str
    status: str
    items: List[BuildPrecheckItemView]

class BuildPrecheckInputView(BaseModel):
    agent_id: str
    git_repository: str
    git_ref: str
    dockerfile_path: str
    build_context_dir: str
    multi_platform_enabled: bool
    platforms: List[str]

class BuildPrecheckView(BaseModel):
    id: str
    status: str
    input: BuildPrecheckInputView
    groups: List[BuildPrecheckGroupView]
```

- [ ] **Step 4: Wire and expose endpoints**

In `wiring.py`:

```python
build_precheck_service = BuildPrecheckService(
    InMemoryBuildPrecheckStore(),
    AgentCommandExecutor(),
    agent_exists=_agent_exists,
    agent_online=_agent_online,
)
```

Export it from `app/deployments/__init__.py`.

Import `asdict` from `dataclasses`, then add route helpers and endpoints:

```python
def _build_precheck_view(task) -> BuildPrecheckView:
    return BuildPrecheckView(
        id=task.id,
        status=task.status,
        input=BuildPrecheckInputView(**asdict(task.input)),
        groups=[
            BuildPrecheckGroupView(
                key=group.key,
                status=group.status,
                items=[
                    BuildPrecheckItemView(
                        key=item.key,
                        status=item.status,
                        message=item.message,
                    )
                    for item in group.items
                ],
            )
            for group in task.groups
        ],
    )

@router.post("/service-build-prechecks", response_model=BuildPrecheckView)
async def create_service_build_precheck_endpoint(
    body: BuildPrecheckRequest,
    background_tasks: BackgroundTasks,
) -> BuildPrecheckView:
    try:
        task = build_precheck_service.start(BuildPrecheckInput(**body.model_dump()))
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    background_tasks.add_task(build_precheck_service.run, task.id)
    return _build_precheck_view(task)

@router.get("/service-build-prechecks/{precheck_id}", response_model=BuildPrecheckView)
async def get_service_build_precheck_endpoint(precheck_id: str) -> BuildPrecheckView:
    task = build_precheck_service.get(precheck_id)
    if task is None:
        raise HTTPException(status_code=404, detail="build precheck not found")
    return _build_precheck_view(task)
```

Extend `_service_view` and `_image_build_view` with the new fields.

- [ ] **Step 5: Run backend tests**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_service_build_prechecks \
  tests.test_deployments \
  tests.test_postgres_storage -v
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add app/schemas/rest.py app/deployments/wiring.py app/deployments/__init__.py \
  app/api/routes.py tests/test_service_build_prechecks.py
git commit -m "feat: expose service build precheck API"
```

## Task 5: Add Frontend Build Setting Models and Validation

**Files:**
- Modify: `frontend/src/api/deployments.ts`
- Modify: `frontend/src/features/services/config/model/serviceConfigForm.ts`
- Modify: `frontend/src/features/services/create/model/serviceCreateWizard.ts`
- Modify: `frontend/src/features/services/create/model/serviceCreateWizard.test.ts`

- [ ] **Step 1: Write failing frontend model tests**

Add to `serviceCreateWizard.test.ts`:

```typescript
it('uses the new build-setting defaults', () => {
  const form = createServiceConfigForm()
  expect(form.multiPlatformBuildEnabled).toBe(false)
  expect(form.buildPlatforms).toEqual([])
  expect(form.buildTimeoutMinutes).toBe(10)
})

it('serializes enabled multi-platform settings', () => {
  const form = createValidBuildForm()
  form.multiPlatformBuildEnabled = true
  form.buildPlatforms = ['linux/amd64', 'linux/arm64']
  form.buildTimeoutMinutes = 60

  expect(serviceConfigFormToPayload(form)).toMatchObject({
    multi_platform_build_enabled: true,
    build_platforms: ['linux/amd64', 'linux/arm64'],
    build_timeout_minutes: 60,
  })
})

it.each([0, 61])('rejects build timeout %s', (minutes) => {
  const form = createValidBuildForm()
  form.buildTimeoutMinutes = minutes
  expect(validateWizardStep(form, 1)).toBe('最长构建时间必须在 1 到 60 分钟之间')
})

it('requires a supported platform when multi-platform build is enabled', () => {
  const form = createValidBuildForm()
  form.multiPlatformBuildEnabled = true
  expect(validateWizardStep(form, 1)).toBe('请至少选择一个构建平台')
  form.buildPlatforms = ['linux/riscv64' as never]
  expect(validateWizardStep(form, 1)).toBe('包含不支持的构建平台')
})
```

Add a local `createValidBuildForm()` helper that fills all existing step-two required fields.

- [ ] **Step 2: Run test and verify RED**

Run:

```bash
npm test -- --run src/features/services/create/model/serviceCreateWizard.test.ts
```

Working directory: `frontend`

Expected: FAIL because the new form fields do not exist.

- [ ] **Step 3: Add API and form types**

In `frontend/src/api/deployments.ts`, define:

```typescript
export type BuildPlatform = 'linux/amd64' | 'linux/arm64'
```

Add to `DockerService`, `ServicePayload`, and `ImageBuild`:

```typescript
multi_platform_build_enabled: boolean
build_platforms: BuildPlatform[]
build_timeout_minutes: number
```

In `ServiceConfigForm`, add:

```typescript
multiPlatformBuildEnabled: boolean
buildPlatforms: BuildPlatform[]
buildTimeoutMinutes: number
```

Defaults:

```typescript
multiPlatformBuildEnabled: false,
buildPlatforms: [],
buildTimeoutMinutes: 10,
```

Conversions:

```typescript
multiPlatformBuildEnabled: config?.multi_platform_build_enabled ?? false,
buildPlatforms: [...(config?.build_platforms ?? [])],
buildTimeoutMinutes: config?.build_timeout_minutes ?? 10,
```

Payload:

```typescript
multi_platform_build_enabled:
  form.buildEnabled && form.multiPlatformBuildEnabled,
build_platforms:
  form.buildEnabled && form.multiPlatformBuildEnabled
    ? [...new Set(form.buildPlatforms)]
    : [],
build_timeout_minutes: Number(form.buildTimeoutMinutes) || 10,
```

- [ ] **Step 4: Add step and payload validation**

Export:

```typescript
export const BUILD_PLATFORM_OPTIONS = [
  'linux/amd64',
  'linux/arm64',
] as const
```

In step two validation:

```typescript
if (
  !Number.isInteger(Number(form.buildTimeoutMinutes))
  || Number(form.buildTimeoutMinutes) < 1
  || Number(form.buildTimeoutMinutes) > 60
) return '最长构建时间必须在 1 到 60 分钟之间'

if (form.multiPlatformBuildEnabled) {
  if (!form.buildPlatforms.length) return '请至少选择一个构建平台'
  if (form.buildPlatforms.some(
    platform => !BUILD_PLATFORM_OPTIONS.includes(platform),
  )) return '包含不支持的构建平台'
}
```

Mirror these checks in `validateServicePayload`.

- [ ] **Step 5: Run frontend tests and build**

Run from `frontend`:

```bash
npm test -- --run src/features/services/create/model/serviceCreateWizard.test.ts
npm run build
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/api/deployments.ts \
  frontend/src/features/services/config/model/serviceConfigForm.ts \
  frontend/src/features/services/create/model/serviceCreateWizard.ts \
  frontend/src/features/services/create/model/serviceCreateWizard.test.ts
git commit -m "feat: add service build setting form model"
```

## Task 6: Add the Frontend Precheck State Machine and API Client

**Files:**
- Create: `frontend/src/api/serviceBuildPrechecks.ts`
- Create: `frontend/src/features/services/create/model/serviceBuildPrecheck.ts`
- Create: `frontend/src/features/services/create/model/serviceBuildPrecheck.test.ts`

- [ ] **Step 1: Write failing snapshot and navigation tests**

Create `serviceBuildPrecheck.test.ts`:

```typescript
import { describe, expect, it } from 'vitest'
import { createServiceConfigForm } from '@/features/services/config/model/serviceConfigForm'
import {
  buildPrecheckSnapshot,
  canLeaveBuildStep,
  isPrecheckCurrent,
} from './serviceBuildPrecheck'

function validForm() {
  const form = createServiceConfigForm()
  Object.assign(form, {
    buildEnabled: true,
    buildAgentId: 'agent-1',
    gitRepository: 'git@example.com:billing/api.git',
    defaultGitBranch: 'main',
    dockerfilePath: 'Dockerfile',
    buildContextDir: '.',
    multiPlatformBuildEnabled: true,
    buildPlatforms: ['linux/amd64'],
  })
  return form
}

describe('service build precheck state', () => {
  it('invalidates a successful check when checked inputs change', () => {
    const form = validForm()
    const snapshot = buildPrecheckSnapshot(form)
    expect(isPrecheckCurrent(form, snapshot)).toBe(true)
    form.gitRepository = 'git@example.com:billing/worker.git'
    expect(isPrecheckCurrent(form, snapshot)).toBe(false)
  })

  it('does not invalidate when only timeout changes', () => {
    const form = validForm()
    const snapshot = buildPrecheckSnapshot(form)
    form.buildTimeoutMinutes = 60
    expect(isPrecheckCurrent(form, snapshot)).toBe(true)
  })

  it('allows disabled builds without a precheck', () => {
    const form = validForm()
    form.buildEnabled = false
    expect(canLeaveBuildStep(form, null, null)).toEqual({ allowed: true })
  })

  it.each(['Pending', 'Running', 'Failed'] as const)(
    'blocks status %s',
    (status) => {
      const form = validForm()
      expect(canLeaveBuildStep(form, status, buildPrecheckSnapshot(form)).allowed)
        .toBe(false)
    },
  )

  it('allows a current successful check', () => {
    const form = validForm()
    const snapshot = buildPrecheckSnapshot(form)
    expect(canLeaveBuildStep(form, 'Succeeded', snapshot))
      .toEqual({ allowed: true })
  })
})
```

- [ ] **Step 2: Run test and verify RED**

Run from `frontend`:

```bash
npm test -- --run src/features/services/create/model/serviceBuildPrecheck.test.ts
```

Expected: ERROR because the model file is missing.

- [ ] **Step 3: Implement the pure state model**

Create `serviceBuildPrecheck.ts`:

```typescript
import type { ServiceConfigForm } from '@/features/services/config/model/serviceConfigForm'

export type PrecheckStatus = 'Pending' | 'Running' | 'Succeeded' | 'Failed'

export interface BuildPrecheckSnapshot {
  agentId: string
  gitRepository: string
  gitRef: string
  dockerfilePath: string
  buildContextDir: string
  multiPlatformEnabled: boolean
  platforms: string[]
}

export function buildPrecheckSnapshot(form: ServiceConfigForm): BuildPrecheckSnapshot {
  return {
    agentId: form.buildAgentId.trim(),
    gitRepository: form.gitRepository.trim(),
    gitRef: form.defaultGitBranch.trim(),
    dockerfilePath: form.dockerfilePath.trim(),
    buildContextDir: form.buildContextDir.trim(),
    multiPlatformEnabled: form.multiPlatformBuildEnabled,
    platforms: form.multiPlatformBuildEnabled
      ? [...form.buildPlatforms].sort()
      : [],
  }
}

export function isPrecheckCurrent(
  form: ServiceConfigForm,
  snapshot: BuildPrecheckSnapshot | null,
): boolean {
  return snapshot !== null
    && JSON.stringify(buildPrecheckSnapshot(form)) === JSON.stringify(snapshot)
}

export function canLeaveBuildStep(
  form: ServiceConfigForm,
  status: PrecheckStatus | null,
  snapshot: BuildPrecheckSnapshot | null,
): { allowed: boolean; message?: string } {
  if (!form.buildEnabled) return { allowed: true }
  if (status === 'Running' || status === 'Pending') {
    return { allowed: false, message: '镜像构建检查仍在进行中' }
  }
  if (status !== 'Succeeded') {
    return { allowed: false, message: '请先完成并通过镜像构建检查' }
  }
  if (!isPrecheckCurrent(form, snapshot)) {
    return { allowed: false, message: '构建信息已变化，请重新检查' }
  }
  return { allowed: true }
}
```

- [ ] **Step 4: Add typed API functions**

Create `frontend/src/api/serviceBuildPrechecks.ts`:

```typescript
import http from './http'
import type { BuildPlatform } from './deployments'

export interface BuildPrecheckRequest {
  agent_id: string
  git_repository: string
  git_ref: string
  dockerfile_path: string
  build_context_dir: string
  multi_platform_enabled: boolean
  platforms: BuildPlatform[]
}

export interface BuildPrecheckItem {
  key: string
  status: 'Pending' | 'Running' | 'Succeeded' | 'Failed' | 'Skipped'
  message: string
}

export interface BuildPrecheckGroup {
  key: 'agent' | 'git' | 'build'
  status: 'Pending' | 'Running' | 'Succeeded' | 'Failed'
  items: BuildPrecheckItem[]
}

export interface BuildPrecheck {
  id: string
  status: 'Pending' | 'Running' | 'Succeeded' | 'Failed'
  input: BuildPrecheckRequest
  groups: BuildPrecheckGroup[]
}

export async function startBuildPrecheck(
  payload: BuildPrecheckRequest,
): Promise<BuildPrecheck> {
  const { data } = await http.post<BuildPrecheck>(
    '/api/service-build-prechecks',
    payload,
  )
  return data
}

export async function fetchBuildPrecheck(id: string): Promise<BuildPrecheck> {
  const { data } = await http.get<BuildPrecheck>(
    `/api/service-build-prechecks/${encodeURIComponent(id)}`,
  )
  return data
}
```

- [ ] **Step 5: Run tests**

Run from `frontend`:

```bash
npm test -- --run src/features/services/create/model/serviceBuildPrecheck.test.ts
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/api/serviceBuildPrechecks.ts \
  frontend/src/features/services/create/model/serviceBuildPrecheck.ts \
  frontend/src/features/services/create/model/serviceBuildPrecheck.test.ts
git commit -m "feat: add build precheck frontend state"
```

## Task 7: Integrate Settings and Precheck Into the Service Creation UI

**Files:**
- Create: `frontend/src/features/services/create/components/ServiceBuildPrecheck.vue`
- Modify: `frontend/src/features/services/create/components/ServiceBuildStep.vue`
- Modify: `frontend/src/features/services/create/components/ServiceReviewStep.vue`
- Modify: `frontend/src/views/ServiceCreate.vue`
- Modify: `frontend/src/components/service-config/BuildSection.vue`
- Modify: `frontend/src/features/services/create/styles/serviceCreate.css`

- [ ] **Step 1: Add build settings controls**

In `ServiceBuildStep.vue`, import `ElCheckbox`, `ElCheckboxGroup`, and `ElInputNumber`. Add props:

```typescript
precheck: BuildPrecheck | null
precheckState: 'idle' | 'running' | 'passed' | 'failed' | 'stale'
```

Add emits:

```typescript
const emit = defineEmits<{ check: [] }>()
```

Render:

```vue
<div class="service-build-settings">
  <div class="service-runtime-group__head">
    <div>
      <strong>构建设置</strong>
      <span>可选配置，不填写时使用默认值。</span>
    </div>
  </div>
  <div class="service-create-field-grid">
    <label class="service-create-field">
      <span>多平台构建</span>
      <ElSwitch v-model="form.multiPlatformBuildEnabled" :disabled="disabled" />
    </label>
    <label v-if="form.multiPlatformBuildEnabled" class="service-create-field">
      <span>构建平台 <em>*</em></span>
      <ElCheckboxGroup v-model="form.buildPlatforms" :disabled="disabled">
        <ElCheckbox value="linux/amd64">linux/amd64</ElCheckbox>
        <ElCheckbox value="linux/arm64">linux/arm64</ElCheckbox>
      </ElCheckboxGroup>
    </label>
    <label class="service-create-field">
      <span>最长构建时间</span>
      <ElInputNumber
        v-model="form.buildTimeoutMinutes"
        :min="1"
        :max="60"
        :step="1"
        :disabled="disabled"
      />
      <small>单位：分钟，范围 1–60。</small>
    </label>
  </div>
</div>

<ServiceBuildPrecheck
  :precheck="precheck"
  :state="precheckState"
  :disabled="disabled"
  @check="emit('check')"
/>
```

Watch `multiPlatformBuildEnabled` locally: when switched on and `buildPlatforms` is empty, assign both supported platforms.

- [ ] **Step 2: Create the presentational precheck component**

`ServiceBuildPrecheck.vue` must contain no API calls. Define labels:

```typescript
const groupLabels = {
  agent: 'Agent 检查',
  git: 'Git 检查',
  build: '构建检查',
}
const itemLabels = {
  agent_online: 'Agent 是否在线',
  docker_available: 'Agent Docker 是否可用',
  buildx_available: '是否支持 buildx',
  git_accessible: 'Git 仓库是否可被构建 Agent 访问',
  git_ref_exists: '分支 / Tag 是否存在',
  git_checkout: '代码是否可以正常拉取',
  dockerfile_exists: 'Dockerfile 是否存在',
  context_directory_exists: '构建上下文是否存在且为目录',
  dockerfile_context_compatible: 'Dockerfile 与构建上下文是否匹配',
}
```

Render groups in response order, status tags/icons, the item message, and a button whose label is “开始检查” or “重新检查”. Disable the button while `state === 'running'`.

- [ ] **Step 3: Add page-owned polling and cleanup**

In `ServiceCreate.vue`, add:

```typescript
const precheck = ref<BuildPrecheck | null>(null)
const checkedSnapshot = ref<BuildPrecheckSnapshot | null>(null)
const precheckError = ref('')
let precheckTimer: number | undefined
let precheckGeneration = 0
```

Computed display state:

```typescript
const precheckState = computed(() => {
  if (!form.buildEnabled || !precheck.value) return 'idle'
  if (!isPrecheckCurrent(form, checkedSnapshot.value)) return 'stale'
  if (precheck.value.status === 'Succeeded') return 'passed'
  if (precheck.value.status === 'Failed') return 'failed'
  return 'running'
})
```

Start:

```typescript
async function runBuildPrecheck() {
  const message = validateWizardStep(form, 1)
  if (message) return ElMessage.warning(message)
  stopPrecheckPolling()
  const generation = ++precheckGeneration
  checkedSnapshot.value = buildPrecheckSnapshot(form)
  precheck.value = await startBuildPrecheck({
    agent_id: checkedSnapshot.value.agentId,
    git_repository: checkedSnapshot.value.gitRepository,
    git_ref: checkedSnapshot.value.gitRef,
    dockerfile_path: checkedSnapshot.value.dockerfilePath,
    build_context_dir: checkedSnapshot.value.buildContextDir,
    multi_platform_enabled: checkedSnapshot.value.multiPlatformEnabled,
    platforms: checkedSnapshot.value.platforms as BuildPlatform[],
  })
  precheckTimer = window.setInterval(
    () => pollBuildPrecheck(generation),
    500,
  )
  await pollBuildPrecheck(generation)
}
```

`pollBuildPrecheck` must ignore stale generations, update `precheck`, and stop on `Succeeded`/`Failed`. On HTTP 404, reset to idle and show “检查结果已过期，请重新检查”. On other errors, stop polling and show “检查状态获取失败”.

Use `onBeforeUnmount(stopPrecheckPolling)`.

- [ ] **Step 4: Enforce navigation and reset rules**

Replace direct steps selection:

```vue
<ServiceCreateSteps :active="activeStep" @select="selectStep" />
```

Implement:

```typescript
function guardBuildStep(): boolean {
  const validation = validateWizardStep(form, 1)
  if (validation) {
    ElMessage.warning(validation)
    return false
  }
  const gate = canLeaveBuildStep(
    form,
    precheck.value?.status ?? null,
    checkedSnapshot.value,
  )
  if (!gate.allowed) {
    ElMessage.warning(gate.message)
    return false
  }
  return true
}

function selectStep(target: number) {
  if (activeStep.value === 1 && target > 1 && !guardBuildStep()) return
  activeStep.value = target
}
```

Call `guardBuildStep()` from `nextStep` when `activeStep.value === 1`.

Although the current step component only permits backward clicks, keep the guard in `selectStep`; this prevents future changes from reintroducing a bypass.

Reset precheck state when:

```typescript
watch(() => form.buildEnabled, (enabled) => {
  if (!enabled) resetPrecheck()
})
```

Call `resetPrecheck()` after successful Compose import. A current successful result becomes stale automatically through the computed snapshot comparison when any checked field changes. Timeout changes remain current because timeout is absent from the snapshot.

- [ ] **Step 5: Show settings in review and existing-service configuration**

In `ServiceReviewStep.vue`, add:

```vue
<div>
  <dt>多平台构建</dt>
  <dd>{{ form.multiPlatformBuildEnabled ? '是' : '否' }}</dd>
</div>
<div v-if="form.multiPlatformBuildEnabled">
  <dt>构建平台</dt>
  <dd>{{ form.buildPlatforms.join(', ') }}</dd>
</div>
<div>
  <dt>最长构建时间</dt>
  <dd>{{ form.buildTimeoutMinutes }} 分钟</dd>
</div>
```

Extend `BuildSection.vue`'s form type and edit/view controls with the same three fields so existing services can change persisted settings.

- [ ] **Step 6: Add responsive styles**

Add classes for:

```css
.service-build-settings,
.service-build-precheck,
.service-build-precheck__group,
.service-build-precheck__item,
.service-build-precheck__message,
.is-succeeded,
.is-failed,
.is-running,
.is-skipped,
.is-stale
```

Use existing border, background, typography, and spacing tokens. At `max-width: 720px`, stack item label/status/message vertically.

- [ ] **Step 7: Run frontend tests and production build**

Run from `frontend`:

```bash
npm test
npm run build
```

Expected: all tests PASS and Vite production build succeeds.

- [ ] **Step 8: Commit**

```bash
git add frontend/src/features/services/create/components/ServiceBuildPrecheck.vue \
  frontend/src/features/services/create/components/ServiceBuildStep.vue \
  frontend/src/features/services/create/components/ServiceReviewStep.vue \
  frontend/src/views/ServiceCreate.vue \
  frontend/src/components/service-config/BuildSection.vue \
  frontend/src/features/services/create/styles/serviceCreate.css
git commit -m "feat: require build precheck in service wizard"
```

## Task 8: Final Verification and Documentation Alignment

**Files:**
- Modify only if verification reveals a defect in files already listed above.

- [ ] **Step 1: Run all frontend verification**

From `frontend`:

```bash
npm test
npm run build
```

Expected: PASS with no TypeScript errors.

- [ ] **Step 2: Run all backend tests in the required conda environment**

From repository root:

```bash
conda run -n devops-control-plane python -m unittest discover -s tests -v
```

Expected: PASS.

- [ ] **Step 3: Run formatting and diff checks**

```bash
git diff --check
git status --short
```

Expected: no whitespace errors; status contains only intentional implementation changes.

- [ ] **Step 4: Perform browser verification**

Start the existing development stack:

```bash
./start.sh
```

Verify:

1. Disabled Git build can leave step two without a precheck.
2. Enabled Git build cannot leave step two before checking.
3. Successful checks appear in Agent → Git → build order.
4. A failed item skips every later item.
5. Editing Agent, repository, ref, Dockerfile, context, multi-platform switch, or platforms marks a passed result stale.
6. Editing timeout from 10 to another valid value does not mark the result stale.
7. Closing and reopening Git build clears the result.
8. Compose import clears the result.
9. Multi-platform defaults to both supported platforms when first enabled.
10. Review displays platforms and timeout.
11. A created service preserves the settings after refresh.
12. A later multi-platform image build uses buildx and a single-platform build uses docker build.

- [ ] **Step 5: Run verification-before-completion review**

Invoke `superpowers:verification-before-completion`, rerun any command it requires, and record exact passing output before claiming completion.

- [ ] **Step 6: Commit any verification fixes**

If verification required changes:

```bash
git add app/deployments app/api/routes.py app/db app/schemas/rest.py \
  frontend/src tests
git commit -m "fix: complete service build precheck verification"
```

If no changes were required, do not create an empty commit.
