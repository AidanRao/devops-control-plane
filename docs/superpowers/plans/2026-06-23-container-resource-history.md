# Container Resource History Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add backend-only, in-memory, 6-hour container CPU and memory history sampling for service containers.

**Architecture:** Keep history in a focused in-memory store keyed by `(agent_id, container_name)` and owned by `ContainerRuntimeService`. A FastAPI lifecycle hook starts one best-effort periodic sampler that scans configured services, samples running containers, and appends compacted points. A service-scoped REST endpoint returns existing samples without requiring the agent to be online.

**Tech Stack:** Python 3.11, FastAPI, Pydantic, asyncio, existing SQLAlchemy repositories, unittest async tests.

---

## File Structure

- Modify `app/deployments/containers.py`: add resource history dataclasses, in-memory store, history lookup, one-shot sampling, and sampler lifecycle methods.
- Modify `app/deployments/wiring.py`: instantiate a shared history store and inject it into `ContainerRuntimeService`.
- Modify `app/schemas/rest.py`: add Pydantic response models for resource history samples and history response.
- Modify `app/api/routes.py`: add mapping helper and the `GET /projects/{project_id}/services/{service_id}/container/resources/history` endpoint.
- Modify `app/main.py`: start the sampler on startup after database initialization and stop it on shutdown.
- Modify `tests/test_deployments.py`: add focused tests for store retention/compaction, sampling behavior, and route mapping.

## Task 1: In-Memory Resource History Store

**Files:**
- Modify: `tests/test_deployments.py`
- Modify: `app/deployments/containers.py`

- [ ] **Step 1: Write failing tests for retention and compaction**

Add these imports near the top of `tests/test_deployments.py`:

```python
from datetime import datetime, timedelta, timezone
```

Add this test class before `DeploymentServiceTests`:

```python
class ContainerResourceHistoryStoreTests(unittest.IsolatedAsyncioTestCase):
    async def test_store_prunes_samples_older_than_six_hours(self) -> None:
        from app.deployments.containers import (
            ContainerResourceHistorySample,
            InMemoryContainerResourceHistoryStore,
        )

        now = datetime(2026, 6, 23, 12, 0, tzinfo=timezone.utc)
        store = InMemoryContainerResourceHistoryStore()

        await store.append(
            "agent-1",
            "billing-api",
            ContainerResourceHistorySample(
                sampled_at=now - timedelta(hours=6, minutes=1),
                cpu_percent=5.0,
                memory_usage="64MiB",
                memory_limit="1GiB",
                memory_percent=6.25,
            ),
            now=now,
        )
        await store.append(
            "agent-1",
            "billing-api",
            ContainerResourceHistorySample(
                sampled_at=now - timedelta(hours=5, minutes=59),
                cpu_percent=10.0,
                memory_usage="128MiB",
                memory_limit="1GiB",
                memory_percent=12.5,
            ),
            now=now,
        )

        history = await store.list("agent-1", "billing-api", now=now)

        self.assertEqual(len(history.items), 1)
        self.assertEqual(history.items[0].cpu_percent, 10.0)
        self.assertEqual(history.agent_id, "agent-1")
        self.assertEqual(history.container_name, "billing-api")

    async def test_store_keeps_recent_samples_denser_than_old_samples(self) -> None:
        from app.deployments.containers import (
            ContainerResourceHistorySample,
            InMemoryContainerResourceHistoryStore,
        )

        now = datetime(2026, 6, 23, 12, 0, tzinfo=timezone.utc)
        store = InMemoryContainerResourceHistoryStore()

        for index in range(6):
            sampled_at = now - timedelta(minutes=2, seconds=(5 - index) * 10)
            await store.append(
                "agent-1",
                "billing-api",
                ContainerResourceHistorySample(
                    sampled_at=sampled_at,
                    cpu_percent=float(index),
                    memory_usage=f"{index}MiB",
                    memory_limit="1GiB",
                    memory_percent=float(index),
                ),
                now=now,
            )

        for index in range(6):
            sampled_at = now - timedelta(hours=2, seconds=(5 - index) * 60)
            await store.append(
                "agent-1",
                "billing-api",
                ContainerResourceHistorySample(
                    sampled_at=sampled_at,
                    cpu_percent=100.0 + index,
                    memory_usage=f"{100 + index}MiB",
                    memory_limit="1GiB",
                    memory_percent=50.0,
                ),
                now=now,
            )

        history = await store.list("agent-1", "billing-api", now=now)
        recent = [item for item in history.items if now - item.sampled_at <= timedelta(minutes=15)]
        old = [item for item in history.items if timedelta(hours=1) < now - item.sampled_at <= timedelta(hours=6)]

        self.assertGreaterEqual(len(recent), 2)
        self.assertEqual(len(old), 1)
        self.assertEqual(old[0].cpu_percent, 105.0)
        self.assertEqual(history.items, sorted(history.items, key=lambda item: item.sampled_at))
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_deployments.ContainerResourceHistoryStoreTests -v
```

Expected: fail with an import error for `ContainerResourceHistorySample` or `InMemoryContainerResourceHistoryStore`.

- [ ] **Step 3: Implement history dataclasses and store**

In `app/deployments/containers.py`, add these imports:

```python
import asyncio
from datetime import datetime, timedelta, timezone
```

Add these dataclasses after `ContainerResourceUsage`:

```python
@dataclass(frozen=True)
class ContainerResourceHistorySample:
    sampled_at: datetime
    cpu_percent: Optional[float] = None
    memory_usage: str = ""
    memory_limit: str = ""
    memory_percent: Optional[float] = None


@dataclass(frozen=True)
class ContainerResourceHistory:
    agent_id: str
    container_name: str
    items: List[ContainerResourceHistorySample] = field(default_factory=list)
```

Add this store class before `ContainerRuntimeService`:

```python
class InMemoryContainerResourceHistoryStore:
    def __init__(self, retention: timedelta = timedelta(hours=6)) -> None:
        self.retention = retention
        self._samples: dict[tuple[str, str], List[ContainerResourceHistorySample]] = {}
        self._lock = asyncio.Lock()

    async def append(
        self,
        agent_id: str,
        container_name: str,
        sample: ContainerResourceHistorySample,
        now: Optional[datetime] = None,
    ) -> None:
        cutoff_now = now or utcnow()
        key = (agent_id, container_name)
        async with self._lock:
            items = self._samples.setdefault(key, [])
            items.append(sample)
            self._samples[key] = self._compact(items, cutoff_now)

    async def list(
        self,
        agent_id: str,
        container_name: str,
        now: Optional[datetime] = None,
    ) -> ContainerResourceHistory:
        cutoff_now = now or utcnow()
        key = (agent_id, container_name)
        async with self._lock:
            items = self._compact(list(self._samples.get(key, [])), cutoff_now)
            self._samples[key] = items
            return ContainerResourceHistory(
                agent_id=agent_id,
                container_name=container_name,
                items=list(items),
            )

    def _compact(
        self,
        items: List[ContainerResourceHistorySample],
        now: datetime,
    ) -> List[ContainerResourceHistorySample]:
        cutoff = now - self.retention
        buckets: dict[tuple[str, int], ContainerResourceHistorySample] = {}
        for item in items:
            sampled_at = ensure_aware_utc(item.sampled_at)
            if sampled_at < cutoff or sampled_at > now:
                continue
            age = now - sampled_at
            bucket_seconds = self._bucket_seconds(age)
            bucket_index = int(sampled_at.timestamp()) // bucket_seconds
            bucket_key = (self._bucket_name(age), bucket_index)
            current = buckets.get(bucket_key)
            normalized = ContainerResourceHistorySample(
                sampled_at=sampled_at,
                cpu_percent=item.cpu_percent,
                memory_usage=item.memory_usage,
                memory_limit=item.memory_limit,
                memory_percent=item.memory_percent,
            )
            if current is None or normalized.sampled_at >= current.sampled_at:
                buckets[bucket_key] = normalized
        return sorted(buckets.values(), key=lambda item: item.sampled_at)

    def _bucket_name(self, age: timedelta) -> str:
        if age <= timedelta(minutes=15):
            return "recent"
        if age <= timedelta(hours=1):
            return "middle"
        return "old"

    def _bucket_seconds(self, age: timedelta) -> int:
        if age <= timedelta(minutes=15):
            return 30
        if age <= timedelta(hours=1):
            return 120
        return 600


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
```

- [ ] **Step 4: Run tests to verify they pass**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_deployments.ContainerResourceHistoryStoreTests -v
```

Expected: both store tests pass.

- [ ] **Step 5: Commit**

Run:

```bash
git add app/deployments/containers.py tests/test_deployments.py
git commit -m "feat: add container resource history store"
```

## Task 2: Runtime Sampling and History Lookup

**Files:**
- Modify: `tests/test_deployments.py`
- Modify: `app/deployments/containers.py`

- [ ] **Step 1: Write failing runtime tests**

Add these tests inside `DeploymentServiceTests`:

```python
    async def test_resource_sampler_stores_running_container_stats(self):
        from app.deployments.containers import (
            ContainerRuntimeService,
            InMemoryContainerResourceHistoryStore,
        )

        project, service = self.create_service()
        now = datetime(2026, 6, 23, 12, 0, tzinfo=timezone.utc)
        self.executor.results = [
            FakeCommandResult(
                0,
                '{"State":{"Status":"running","Running":true},'
                '"Config":{"Image":"registry.example.com/billing/api:20260623"},'
                '"NetworkSettings":{"Ports":{}}}\n',
                "",
            ),
            FakeCommandResult(
                0,
                '{"CPUPerc":"22.25%","MemUsage":"256MiB / 2GiB","MemPerc":"12.50%"}\n',
                "",
            ),
        ]
        history_store = InMemoryContainerResourceHistoryStore()
        runtime = ContainerRuntimeService(
            self.service_repo,
            self.project_repo,
            self.executor,
            agent_online=lambda agent_id: agent_id == "agent-1",
            history_store=history_store,
            now=lambda: now,
        )

        await runtime.sample_all_running_containers()
        history = await runtime.get_resource_history(project.id, service.id)

        self.assertEqual(history.agent_id, "agent-1")
        self.assertEqual(history.container_name, "billing-api")
        self.assertEqual(len(history.items), 1)
        self.assertEqual(history.items[0].sampled_at, now)
        self.assertEqual(history.items[0].cpu_percent, 22.25)
        self.assertEqual(history.items[0].memory_usage, "256MiB")
        self.assertEqual(history.items[0].memory_limit, "2GiB")
        self.assertEqual(history.items[0].memory_percent, 12.5)

    async def test_resource_sampler_continues_after_missing_container(self):
        from app.deployments.containers import (
            ContainerRuntimeService,
            InMemoryContainerResourceHistoryStore,
        )

        project = self.project_service.create_project("Billing")
        self.service_service.create_service(
            project_id=project.id,
            name="missing",
            default_agent_id="agent-1",
            container_name="missing-api",
            image_repository="registry.example.com/billing/missing",
        )
        good = self.service_service.create_service(
            project_id=project.id,
            name="good",
            default_agent_id="agent-1",
            container_name="good-api",
            image_repository="registry.example.com/billing/good",
        )
        self.executor.results = [
            FakeCommandResult(1, "", "No such container\n"),
            FakeCommandResult(
                0,
                '{"State":{"Status":"running","Running":true},'
                '"Config":{"Image":"registry.example.com/billing/good:20260623"},'
                '"NetworkSettings":{"Ports":{}}}\n',
                "",
            ),
            FakeCommandResult(
                0,
                '{"CPUPerc":"3.00%","MemUsage":"64MiB / 1GiB","MemPerc":"6.25%"}\n',
                "",
            ),
        ]
        history_store = InMemoryContainerResourceHistoryStore()
        runtime = ContainerRuntimeService(
            self.service_repo,
            self.project_repo,
            self.executor,
            agent_online=lambda agent_id: agent_id == "agent-1",
            history_store=history_store,
            now=lambda: datetime(2026, 6, 23, 12, 0, tzinfo=timezone.utc),
        )

        await runtime.sample_all_running_containers()
        history = await runtime.get_resource_history(project.id, good.id)

        self.assertEqual(len(history.items), 1)
        self.assertEqual(history.items[0].cpu_percent, 3.0)
        self.assertEqual(
            self.executor.commands,
            [
                "docker inspect --format '{{json .}}' missing-api",
                "docker inspect --format '{{json .}}' good-api",
                "docker stats --no-stream --format '{{json .}}' good-api",
            ],
        )
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_deployments.DeploymentServiceTests.test_resource_sampler_stores_running_container_stats tests.test_deployments.DeploymentServiceTests.test_resource_sampler_continues_after_missing_container -v
```

Expected: fail with `ContainerRuntimeService.__init__()` not accepting `history_store` or missing sampling methods.

- [ ] **Step 3: Extend `ContainerRuntimeService` constructor and history methods**

Update `ContainerRuntimeService.__init__` in `app/deployments/containers.py`:

```python
    def __init__(
        self,
        service_repository: ServiceRepository,
        project_repository: ProjectRepository,
        executor: CommandExecutor,
        agent_online: Callable[[str], bool],
        history_store: Optional[InMemoryContainerResourceHistoryStore] = None,
        now: Callable[[], datetime] = utcnow,
        sampler_interval_seconds: float = 30,
    ) -> None:
        self.service_repository = service_repository
        self.project_repository = project_repository
        self.executor = executor
        self.agent_online = agent_online
        self.history_store = history_store or InMemoryContainerResourceHistoryStore()
        self.now = now
        self.sampler_interval_seconds = sampler_interval_seconds
        self._sampler_task: Optional[asyncio.Task] = None
```

Add these public methods after `get_logs`:

```python
    async def get_resource_history(self, project_id: str, service_id: str) -> ContainerResourceHistory:
        service = self._require_service(project_id, service_id)
        return await self.history_store.list(
            service.default_agent_id,
            service.container_name,
            now=self.now(),
        )

    async def sample_all_running_containers(self) -> None:
        for service in self.service_repository.list_services():
            if not service.default_agent_id or not service.container_name:
                continue
            if not self.agent_online(service.default_agent_id):
                continue
            try:
                sample = await self._sample_running_container_resources(
                    service.default_agent_id,
                    service.container_name,
                )
            except Exception:
                continue
            if sample is None:
                continue
            await self.history_store.append(
                service.default_agent_id,
                service.container_name,
                sample,
                now=self.now(),
            )
```

Add this private method after `_read_resources`:

```python
    async def _sample_running_container_resources(
        self,
        agent_id: str,
        container_name: str,
    ) -> Optional[ContainerResourceHistorySample]:
        inspect_result = await self.executor.execute(
            agent_id,
            f"docker inspect --format '{{{{json .}}}}' {shlex.quote(container_name)}",
            timeout_seconds=10,
        )
        if inspect_result.exit_code != 0:
            return None
        payload = self._parse_inspect(inspect_result.stdout)
        state = payload.get("State") or {}
        if not bool(state.get("Running")):
            return None
        resources = await self._read_resources(agent_id, container_name)
        if resources is None:
            return None
        return ContainerResourceHistorySample(
            sampled_at=self.now(),
            cpu_percent=resources.cpu_percent,
            memory_usage=resources.memory_usage,
            memory_limit=resources.memory_limit,
            memory_percent=resources.memory_percent,
        )
```

- [ ] **Step 4: Run tests to verify they pass**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_deployments.DeploymentServiceTests.test_resource_sampler_stores_running_container_stats tests.test_deployments.DeploymentServiceTests.test_resource_sampler_continues_after_missing_container -v
```

Expected: both runtime sampling tests pass.

- [ ] **Step 5: Commit**

Run:

```bash
git add app/deployments/containers.py tests/test_deployments.py
git commit -m "feat: sample container resource history"
```

## Task 3: Sampler Lifecycle

**Files:**
- Modify: `tests/test_deployments.py`
- Modify: `app/deployments/containers.py`

- [ ] **Step 1: Write failing lifecycle test**

Add this test inside `DeploymentServiceTests`:

```python
    async def test_resource_sampler_lifecycle_starts_once_and_stops(self):
        from app.deployments.containers import ContainerRuntimeService

        runtime = ContainerRuntimeService(
            self.service_repo,
            self.project_repo,
            self.executor,
            agent_online=lambda agent_id: False,
            sampler_interval_seconds=3600,
        )

        runtime.start_resource_history_sampler()
        first_task = runtime._sampler_task
        runtime.start_resource_history_sampler()

        self.assertIs(runtime._sampler_task, first_task)
        self.assertIsNotNone(first_task)
        self.assertFalse(first_task.done())

        await runtime.stop_resource_history_sampler()

        self.assertIsNone(runtime._sampler_task)
        self.assertTrue(first_task.cancelled())
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_deployments.DeploymentServiceTests.test_resource_sampler_lifecycle_starts_once_and_stops -v
```

Expected: fail with missing `start_resource_history_sampler`.

- [ ] **Step 3: Implement lifecycle methods**

Add these methods to `ContainerRuntimeService` after `sample_all_running_containers`:

```python
    def start_resource_history_sampler(self) -> None:
        if self._sampler_task is not None and not self._sampler_task.done():
            return
        self._sampler_task = asyncio.create_task(self._run_resource_history_sampler())

    async def stop_resource_history_sampler(self) -> None:
        if self._sampler_task is None:
            return
        task = self._sampler_task
        self._sampler_task = None
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    async def _run_resource_history_sampler(self) -> None:
        while True:
            await self.sample_all_running_containers()
            await asyncio.sleep(self.sampler_interval_seconds)
```

- [ ] **Step 4: Run lifecycle test**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_deployments.DeploymentServiceTests.test_resource_sampler_lifecycle_starts_once_and_stops -v
```

Expected: lifecycle test passes.

- [ ] **Step 5: Commit**

Run:

```bash
git add app/deployments/containers.py tests/test_deployments.py
git commit -m "feat: add resource sampler lifecycle"
```

## Task 4: REST Schema, Route, and App Wiring

**Files:**
- Modify: `tests/test_deployments.py`
- Modify: `app/schemas/rest.py`
- Modify: `app/api/routes.py`
- Modify: `app/deployments/wiring.py`
- Modify: `app/main.py`

- [ ] **Step 1: Write failing API mapping test**

Add this test inside `DeploymentServiceTests`:

```python
    async def test_container_resource_history_view_maps_domain_history(self):
        from app.api.routes import _container_resource_history_view
        from app.deployments.containers import (
            ContainerResourceHistory,
            ContainerResourceHistorySample,
        )

        sampled_at = datetime(2026, 6, 23, 12, 0, tzinfo=timezone.utc)
        view = _container_resource_history_view(
            ContainerResourceHistory(
                agent_id="agent-1",
                container_name="billing-api",
                items=[
                    ContainerResourceHistorySample(
                        sampled_at=sampled_at,
                        cpu_percent=12.5,
                        memory_usage="128MiB",
                        memory_limit="1GiB",
                        memory_percent=12.5,
                    )
                ],
            )
        )

        self.assertEqual(view.agent_id, "agent-1")
        self.assertEqual(view.container_name, "billing-api")
        self.assertEqual(view.items[0].sampled_at, sampled_at)
        self.assertEqual(view.items[0].cpu_percent, 12.5)
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_deployments.DeploymentServiceTests.test_container_resource_history_view_maps_domain_history -v
```

Expected: fail with missing `_container_resource_history_view`.

- [ ] **Step 3: Add REST schemas**

In `app/schemas/rest.py`, add these classes after `ContainerResourceUsageView`:

```python
class ContainerResourceHistoryPointView(BaseModel):
    sampled_at: datetime
    cpu_percent: Optional[float] = None
    memory_usage: str = ""
    memory_limit: str = ""
    memory_percent: Optional[float] = None


class ContainerResourceHistoryView(BaseModel):
    agent_id: str
    container_name: str
    items: List[ContainerResourceHistoryPointView] = Field(default_factory=list)
```

- [ ] **Step 4: Add route imports, mapper, and endpoint**

In `app/api/routes.py`, add `ContainerResourceHistoryPointView` and `ContainerResourceHistoryView` to the schema imports.

Add this mapper after `_container_status_view`:

```python
def _container_resource_history_view(history) -> ContainerResourceHistoryView:
    return ContainerResourceHistoryView(
        agent_id=history.agent_id,
        container_name=history.container_name,
        items=[
            ContainerResourceHistoryPointView(
                sampled_at=item.sampled_at,
                cpu_percent=item.cpu_percent,
                memory_usage=item.memory_usage,
                memory_limit=item.memory_limit,
                memory_percent=item.memory_percent,
            )
            for item in history.items
        ],
    )
```

Add this endpoint after `get_container_status_endpoint`:

```python
@router.get(
    "/projects/{project_id}/services/{service_id}/container/resources/history",
    response_model=ContainerResourceHistoryView,
)
async def get_container_resource_history_endpoint(
    project_id: str,
    service_id: str,
) -> ContainerResourceHistoryView:
    try:
        return _container_resource_history_view(
            await container_runtime_service.get_resource_history(project_id, service_id)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
```

- [ ] **Step 5: Wire shared store and app lifecycle**

In `app/deployments/wiring.py`, update the import:

```python
from .containers import ContainerRuntimeService, InMemoryContainerResourceHistoryStore
```

Add the shared store before `container_runtime_service`:

```python
container_resource_history_store = InMemoryContainerResourceHistoryStore()
```

Pass it into `ContainerRuntimeService`:

```python
container_runtime_service = ContainerRuntimeService(
    service_repository,
    project_repository,
    AgentCommandExecutor(),
    agent_online=_agent_online,
    history_store=container_resource_history_store,
)
```

In `app/main.py`, add this import:

```python
from .deployments import container_runtime_service
```

Update startup:

```python
@app.on_event("startup")
async def startup() -> None:
    init_database()
    container_runtime_service.start_resource_history_sampler()
```

Add shutdown:

```python
@app.on_event("shutdown")
async def shutdown() -> None:
    await container_runtime_service.stop_resource_history_sampler()
```

- [ ] **Step 6: Run API mapping test**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_deployments.DeploymentServiceTests.test_container_resource_history_view_maps_domain_history -v
```

Expected: API mapping test passes.

- [ ] **Step 7: Commit**

Run:

```bash
git add app/schemas/rest.py app/api/routes.py app/deployments/wiring.py app/main.py tests/test_deployments.py
git commit -m "feat: expose container resource history api"
```

## Task 5: Full Verification

**Files:**
- No code changes expected.

- [ ] **Step 1: Run focused container tests**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_deployments.ContainerResourceHistoryStoreTests tests.test_deployments.DeploymentServiceTests.test_resource_sampler_stores_running_container_stats tests.test_deployments.DeploymentServiceTests.test_resource_sampler_continues_after_missing_container tests.test_deployments.DeploymentServiceTests.test_resource_sampler_lifecycle_starts_once_and_stops tests.test_deployments.DeploymentServiceTests.test_container_resource_history_view_maps_domain_history tests.test_deployments.DeploymentServiceTests.test_container_status_collects_inspect_and_stats_without_logs -v
```

Expected: all focused tests pass.

- [ ] **Step 2: Run backend test suite**

Run:

```bash
conda run -n devops-control-plane python -m unittest discover -s tests -v
```

Expected: all tests pass.

- [ ] **Step 3: Inspect git diff**

Run:

```bash
git diff --stat HEAD
git diff -- app/deployments/containers.py app/schemas/rest.py app/api/routes.py app/deployments/wiring.py app/main.py tests/test_deployments.py
```

Expected: diff only contains the container resource history backend feature and tests.
