# Docker Network Support Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add project-owned Docker bridge networks that services can select, with deployment-time automatic network creation on the target Agent.

**Architecture:** Introduce a `ProjectNetwork` domain entity, repository, service, REST API, and frontend management UI. Replace the service free-text `network` field with `network_id`; repositories attach the selected network's display and Docker names for API responses and deployment. The deployment runner adds an `Ensure Docker network` step before touching the old container and uses `docker run --network <docker_name>`.

**Tech Stack:** FastAPI, Pydantic, SQLAlchemy Core, unittest, Vue 3, TypeScript, Element Plus, Vitest.

---

## File Structure

Backend:

- `app/db/schema.py`: add `project_networks`, replace `services.network` metadata with `services.network_id`.
- `app/db/session.py`: expand the lightweight database init helper so existing databases get `project_networks` and `services.network_id`.
- `app/deployments/domain.py`: add `ProjectNetwork`; add `network_id`, `network_name`, and `network_docker_name` to `DockerService`.
- `app/deployments/repositories.py`: add `ProjectNetworkRepository` protocol and `PostgresProjectNetworkRepository`; update service persistence and service loading joins.
- `app/deployments/services.py`: add `ProjectNetworkService`; validate service `network_id` belongs to the same project; remove free-text network normalization.
- `app/deployments/runner.py`: add `Ensure Docker network` before old-container inspect/stop/remove and pass `--network <network_docker_name>`.
- `app/deployments/wiring.py` and `app/deployments/__init__.py`: instantiate and export the network repository/service.
- `app/schemas/rest.py`: add network payload/view/response schemas; replace service `network` payload with `network_id` and optional response fields.
- `app/api/routes.py`: add network endpoints and mapper; update service mapper.
- `tests/test_deployments.py` and `tests/test_postgres_storage.py`: cover domain behavior, persistence, and runner behavior.

Frontend:

- `frontend/src/api/deployments.ts`: add `ProjectNetwork` types and API calls; replace service `network` with `network_id`, `network_name`, `network_docker_name`.
- `frontend/src/features/services/config/model/serviceConfigForm.ts`: replace `network` with `networkId`.
- `frontend/src/features/services/create/model/serviceCreateWizard.ts`: update preview and validation to use selected network metadata.
- `frontend/src/features/services/create/model/serviceCreateWizard.test.ts`: update model tests.
- `frontend/src/features/services/create/components/ServiceRuntimeStep.vue`: replace network input with select.
- `frontend/src/components/service-config/NetworkSection.vue`: replace network input with select.
- `frontend/src/components/service-tabs/ConfigTab.vue`, `frontend/src/views/ServiceCreate.vue`, and `frontend/src/views/ServiceDetail.vue`: load and pass project networks.
- `frontend/src/views/ProjectDetail.vue`: add project network management section.

---

### Task 1: Backend Network Storage

**Files:**
- Modify: `app/db/schema.py`
- Modify: `app/db/session.py`
- Modify: `app/deployments/domain.py`
- Modify: `app/deployments/repositories.py`
- Test: `tests/test_postgres_storage.py`
- Test: `tests/test_deployments.py`

- [ ] **Step 1: Write failing persistence tests**

Add this test to `tests/test_postgres_storage.py` inside `PostgresStorageTests`:

```python
def test_project_network_repository_persists_networks(self) -> None:
    from app.deployments.repositories import (
        PostgresProjectNetworkRepository,
        PostgresProjectRepository,
    )
    from app.deployments.services import ProjectNetworkService, ProjectService

    project_repo = PostgresProjectRepository(self.session_factory)
    network_repo = PostgresProjectNetworkRepository(self.session_factory)
    project = ProjectService(project_repo).create_project("Joinup")
    network_service = ProjectNetworkService(network_repo, project_repo)

    network = network_service.create_network(
        project.id,
        name="Joinup",
        docker_name="joinup",
    )
    updated = network_service.update_network(
        project.id,
        network.id,
        name="Joinup Internal",
        docker_name="joinup-internal",
    )
    reloaded = network_repo.get_network(network.id)

    self.assertEqual(updated.driver, "bridge")
    self.assertEqual(reloaded.name, "Joinup Internal")
    self.assertEqual(reloaded.docker_name, "joinup-internal")
    self.assertEqual(
        [item.id for item in network_service.list_networks(project.id)],
        [network.id],
    )
```

Add this test to `tests/test_deployments.py` inside `DeploymentServiceTests`:

```python
def test_project_network_rejects_duplicate_docker_name(self) -> None:
    from app.deployments.repositories import PostgresProjectNetworkRepository
    from app.deployments.services import ProjectNetworkService

    network_service = ProjectNetworkService(
        PostgresProjectNetworkRepository(self.session_factory),
        self.project_repo,
    )
    first = self.project_service.create_project("Joinup")
    second = self.project_service.create_project("Billing")

    network_service.create_network(first.id, "Joinup", "joinup")

    with self.assertRaisesRegex(ValueError, "docker network name already exists"):
        network_service.create_network(second.id, "Joinup Copy", "joinup")
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_postgres_storage.PostgresStorageTests.test_project_network_repository_persists_networks \
  tests.test_deployments.DeploymentServiceTests.test_project_network_rejects_duplicate_docker_name -v
```

Expected: FAIL because `ProjectNetworkService` and `PostgresProjectNetworkRepository` do not exist.

- [ ] **Step 3: Add schema and domain model**

In `app/db/schema.py`, add `project_networks` after `projects`:

```python
project_networks = Table(
    "project_networks",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("project_id", String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("name", String(100), nullable=False),
    Column("docker_name", String(200), nullable=False, unique=True),
    Column("driver", String(40), nullable=False, default="bridge"),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
```

In the `services` table, replace:

```python
Column("network", String(200), nullable=False, default=""),
```

with:

```python
Column("network_id", String(64), ForeignKey("project_networks.id", ondelete="SET NULL"), nullable=True, index=True),
```

In `app/deployments/domain.py`, add:

```python
@dataclass
class ProjectNetwork:
    id: str
    project_id: str
    name: str
    docker_name: str
    driver: str = "bridge"
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
```

Update `DockerService` fields from:

```python
network: str = ""
```

to:

```python
network_id: str = ""
network_name: str = ""
network_docker_name: str = ""
```

- [ ] **Step 4: Add database init support**

In `app/db/session.py`, keep the existing `ensure_build_columns` function name and add network changes inside it. Preserve `ensure_service_build_columns` as a wrapper for callers.

Add these statements when the relevant tables already exist:

```python
if "project_networks" not in table_names and "projects" in table_names:
    statements.append(
        "CREATE TABLE project_networks ("
        "id VARCHAR(64) PRIMARY KEY, "
        "project_id VARCHAR(64) NOT NULL, "
        "name VARCHAR(100) NOT NULL, "
        "docker_name VARCHAR(200) NOT NULL UNIQUE, "
        "driver VARCHAR(40) NOT NULL DEFAULT 'bridge', "
        "created_at DATETIME NOT NULL, "
        "updated_at DATETIME NOT NULL, "
        "FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE"
        ")"
    )
if "services" in table_names:
    existing = {column["name"] for column in inspector.get_columns("services")}
    if "network_id" not in existing:
        statements.append("ALTER TABLE services ADD COLUMN network_id VARCHAR(64)")
```

Keep the existing build-column additions in the same helper.

- [ ] **Step 5: Implement repository protocol and Postgres repository**

In `app/deployments/repositories.py`, import `project_networks` and `ProjectNetwork`. Add this protocol:

```python
class ProjectNetworkRepository(Protocol):
    def list_networks(self, project_id: str) -> List[ProjectNetwork]:
        ...

    def get_network(self, network_id: str) -> Optional[ProjectNetwork]:
        ...

    def find_by_docker_name(self, docker_name: str) -> Optional[ProjectNetwork]:
        ...

    def save_network(self, network: ProjectNetwork) -> ProjectNetwork:
        ...

    def delete_network(self, network_id: str) -> bool:
        ...

    def count_services(self, network_id: str) -> int:
        ...
```

Add this implementation near `PostgresProjectRepository`:

```python
class PostgresProjectNetworkRepository:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def list_networks(self, project_id: str) -> List[ProjectNetwork]:
        stmt = (
            select(project_networks)
            .where(project_networks.c.project_id == project_id)
            .order_by(project_networks.c.created_at)
        )
        with self.session_factory() as session:
            rows = session.execute(stmt).mappings().all()
            return [self._network(row) for row in rows]

    def get_network(self, network_id: str) -> Optional[ProjectNetwork]:
        with self.session_factory() as session:
            row = session.execute(
                select(project_networks).where(project_networks.c.id == network_id)
            ).mappings().first()
            return self._network(row) if row else None

    def find_by_docker_name(self, docker_name: str) -> Optional[ProjectNetwork]:
        with self.session_factory() as session:
            row = session.execute(
                select(project_networks).where(project_networks.c.docker_name == docker_name)
            ).mappings().first()
            return self._network(row) if row else None

    def save_network(self, network: ProjectNetwork) -> ProjectNetwork:
        network.updated_at = utcnow()
        with self.session_factory.begin() as session:
            existing_created_at = session.execute(
                select(project_networks.c.created_at).where(project_networks.c.id == network.id)
            ).scalar_one_or_none()
            values = {
                "project_id": network.project_id,
                "name": network.name,
                "docker_name": network.docker_name,
                "driver": network.driver,
                "updated_at": network.updated_at,
            }
            if existing_created_at is None:
                session.execute(
                    project_networks.insert().values(
                        id=network.id,
                        created_at=network.created_at,
                        **values,
                    )
                )
            else:
                network.created_at = existing_created_at
                session.execute(
                    project_networks.update()
                    .where(project_networks.c.id == network.id)
                    .values(**values)
                )
        return network

    def delete_network(self, network_id: str) -> bool:
        with self.session_factory.begin() as session:
            exists = session.execute(
                select(project_networks.c.id).where(project_networks.c.id == network_id)
            ).first()
            if not exists:
                return False
            session.execute(delete(project_networks).where(project_networks.c.id == network_id))
            return True

    def count_services(self, network_id: str) -> int:
        with self.session_factory() as session:
            return int(
                session.execute(
                    select(func.count()).select_from(services).where(services.c.network_id == network_id)
                ).scalar_one()
            )

    def _network(self, row) -> ProjectNetwork:
        return ProjectNetwork(
            id=row["id"],
            project_id=row["project_id"],
            name=row["name"],
            docker_name=row["docker_name"],
            driver=row["driver"] or "bridge",
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
```

- [ ] **Step 6: Implement ProjectNetworkService**

In `app/deployments/services.py`, import `ProjectNetwork` and `ProjectNetworkRepository`. Add:

```python
class ProjectNetworkService:
    def __init__(
        self,
        repository: ProjectNetworkRepository,
        project_repository: ProjectRepository,
    ) -> None:
        self.repository = repository
        self.project_repository = project_repository

    def list_networks(self, project_id: str) -> List[ProjectNetwork]:
        self._require_project(project_id)
        return self.repository.list_networks(project_id)

    def get_network(self, project_id: str, network_id: str) -> Optional[ProjectNetwork]:
        network = self.repository.get_network(network_id)
        if network is None or network.project_id != project_id:
            return None
        return network

    def create_network(self, project_id: str, name: str, docker_name: str) -> ProjectNetwork:
        self._require_project(project_id)
        network = ProjectNetwork(
            id=str(uuid.uuid4()),
            project_id=project_id,
            name=self._clean_name(name),
            docker_name=self._clean_docker_name(docker_name),
            driver="bridge",
        )
        self._ensure_docker_name_available(network.docker_name)
        return self.repository.save_network(network)

    def update_network(
        self,
        project_id: str,
        network_id: str,
        name: str,
        docker_name: str,
    ) -> ProjectNetwork:
        network = self.get_network(project_id, network_id)
        if network is None:
            raise KeyError("project network not found")
        next_docker_name = self._clean_docker_name(docker_name)
        existing = self.repository.find_by_docker_name(next_docker_name)
        if existing is not None and existing.id != network.id:
            raise ValueError("docker network name already exists")
        network.name = self._clean_name(name)
        network.docker_name = next_docker_name
        network.driver = "bridge"
        return self.repository.save_network(network)

    def delete_network(self, project_id: str, network_id: str) -> bool:
        network = self.get_network(project_id, network_id)
        if network is None:
            return False
        if self.repository.count_services(network.id):
            raise ValueError("project network is used by service")
        return self.repository.delete_network(network.id)

    def _require_project(self, project_id: str) -> None:
        if self.project_repository.get_project(project_id) is None:
            raise KeyError("project not found")

    def _clean_name(self, value: str) -> str:
        clean = str(value or "").strip()
        if not clean:
            raise ValueError("network name is required")
        return clean

    def _clean_docker_name(self, value: str) -> str:
        clean = str(value or "").strip()
        if not clean:
            raise ValueError("docker network name is required")
        return clean

    def _ensure_docker_name_available(self, docker_name: str) -> None:
        if self.repository.find_by_docker_name(docker_name) is not None:
            raise ValueError("docker network name already exists")
```

- [ ] **Step 7: Run tests to verify storage passes**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_postgres_storage.PostgresStorageTests.test_project_network_repository_persists_networks \
  tests.test_deployments.DeploymentServiceTests.test_project_network_rejects_duplicate_docker_name -v
```

Expected: PASS.

- [ ] **Step 8: Commit backend network storage**

```bash
git add app/db/schema.py app/db/session.py app/deployments/domain.py app/deployments/repositories.py app/deployments/services.py tests/test_postgres_storage.py tests/test_deployments.py
git commit -m "feat: add project docker network storage"
```

---

### Task 2: Service `network_id` Model and API

**Files:**
- Modify: `app/deployments/repositories.py`
- Modify: `app/deployments/services.py`
- Modify: `app/deployments/wiring.py`
- Modify: `app/deployments/__init__.py`
- Modify: `app/schemas/rest.py`
- Modify: `app/api/routes.py`
- Test: `tests/test_deployments.py`
- Test: `tests/test_postgres_storage.py`

- [ ] **Step 1: Write failing service network tests**

In `tests/test_deployments.py`, update `DeploymentServiceTests.setUp` to create one network repository and service:

```python
from app.deployments.repositories import PostgresProjectNetworkRepository
from app.deployments.services import ProjectNetworkService

self.network_repo = PostgresProjectNetworkRepository(self.session_factory)
self.network_service = ProjectNetworkService(self.network_repo, self.project_repo)
```

Add:

```python
def test_service_can_select_project_network(self) -> None:
    project = self.project_service.create_project("Joinup")
    network = self.network_service.create_network(project.id, "Joinup", "joinup")

    service = self.service_service.create_service(
        project_id=project.id,
        name="gateway",
        default_agent_id="agent-1",
        container_name="gateway",
        image_repository_id=self.image_repository.id,
        network_id=network.id,
    )

    self.assertEqual(service.network_id, network.id)
    self.assertEqual(service.network_name, "Joinup")
    self.assertEqual(service.network_docker_name, "joinup")
```

Add:

```python
def test_service_rejects_network_from_another_project(self) -> None:
    first = self.project_service.create_project("Joinup")
    second = self.project_service.create_project("Billing")
    network = self.network_service.create_network(first.id, "Joinup", "joinup")

    with self.assertRaisesRegex(ValueError, "project network does not belong to project"):
        self.service_service.create_service(
            project_id=second.id,
            name="api",
            default_agent_id="agent-1",
            container_name="billing-api",
            image_repository_id=self.image_repository.id,
            network_id=network.id,
        )
```

In `tests/test_postgres_storage.py`, add after service reload:

```python
self.assertEqual(reloaded_service.network_id, service.network_id)
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_deployments.DeploymentServiceTests.test_service_can_select_project_network \
  tests.test_deployments.DeploymentServiceTests.test_service_rejects_network_from_another_project -v
```

Expected: FAIL because `ServiceService` does not accept or attach `network_id`.

- [ ] **Step 3: Wire network repository into service layer**

In `app/deployments/services.py`, change `ServiceService.__init__` to accept `network_repository`:

```python
def __init__(
    self,
    repository: ServiceRepository,
    project_repository: ProjectRepository,
    agent_exists: Callable[[str], bool],
    image_registry_service: ImageRegistryService,
    network_repository: ProjectNetworkRepository,
) -> None:
    self.repository = repository
    self.project_repository = project_repository
    self.agent_exists = agent_exists
    self.image_registry_service = image_registry_service
    self.network_repository = network_repository
```

In `tests/test_deployments.py`, update the `ServiceService` construction in `DeploymentServiceTests.setUp`:

```python
self.service_service = ServiceService(
    self.service_repo,
    self.project_repo,
    agent_exists=lambda agent_id: agent_id == "agent-1",
    image_registry_service=self.image_registry_service,
    network_repository=self.network_repo,
)
```

In `tests/test_postgres_storage.py`, create a network repository before constructing `ServiceService`:

```python
from app.deployments.repositories import PostgresProjectNetworkRepository

network_repo = PostgresProjectNetworkRepository(self.session_factory)
service_service = ServiceService(
    service_repo,
    project_repo,
    agent_exists=lambda agent_id: agent_id == "agent-1",
    image_registry_service=image_registry_service,
    network_repository=network_repo,
)
```

In `app/deployments/wiring.py`, pass `project_network_repository` to `ServiceService` after creating it in Task 2 Step 8.

- [ ] **Step 4: Replace service persistence fields**

In `PostgresServiceRepository.save_service`, replace:

```python
"network": service.network,
```

with:

```python
"network_id": service.network_id or None,
```

In `_service`, replace:

```python
network=row["network"] or "",
```

with:

```python
network_id=row.get("network_id") or "",
network_name=row.get("network_name") or "",
network_docker_name=row.get("network_docker_name") or "",
```

Update `list_services` and `get_service` queries to outer join `project_networks`:

```python
service_columns = [
    services,
    project_networks.c.name.label("network_name"),
    project_networks.c.docker_name.label("network_docker_name"),
]
stmt = (
    select(*service_columns)
    .select_from(services.outerjoin(project_networks, services.c.network_id == project_networks.c.id))
    .order_by(services.c.created_at)
)
```

For `get_service`, use the same `select_from` and `where(services.c.id == service_id)`.

- [ ] **Step 5: Validate `network_id` in ServiceService**

In `create_service`, replace:

```python
network=str(values.get("network") or "").strip(),
```

with:

```python
network_id=str(values.get("network_id") or "").strip(),
```

In `update_service`, remove `service.network = service.network.strip()` and add:

```python
service.network_id = str(service.network_id or "").strip()
```

In `_validate_service`, add:

```python
if service.network_id:
    network = self.network_repository.get_network(service.network_id)
    if network is None:
        raise KeyError("project network not found")
    if network.project_id != service.project_id:
        raise ValueError("project network does not belong to project")
    service.network_name = network.name
    service.network_docker_name = network.docker_name
else:
    service.network_name = ""
    service.network_docker_name = ""
```

- [ ] **Step 6: Update REST schemas and mappers**

In `app/schemas/rest.py`, add:

```python
class ProjectNetworkPayload(BaseModel):
    name: str = Field(..., max_length=100)
    docker_name: str = Field(..., max_length=200)


class ProjectNetworkView(ProjectNetworkPayload):
    id: str
    project_id: str
    driver: str = "bridge"
    created_at: datetime
    updated_at: datetime


class ProjectNetworksResponse(BaseModel):
    items: List[ProjectNetworkView] = Field(default_factory=list)
```

In `ServicePayload`, replace:

```python
network: str = Field(default="", max_length=200)
```

with:

```python
network_id: str = Field(default="", max_length=64)
```

In `ServiceView`, add:

```python
network_name: str = ""
network_docker_name: str = ""
```

In `app/api/routes.py`, import the new schemas and add:

```python
def _project_network_view(network) -> ProjectNetworkView:
    return ProjectNetworkView(
        id=network.id,
        project_id=network.project_id,
        name=network.name,
        docker_name=network.docker_name,
        driver=network.driver,
        created_at=network.created_at,
        updated_at=network.updated_at,
    )
```

Update `_service_view` to use:

```python
network_id=service.network_id,
network_name=service.network_name,
network_docker_name=service.network_docker_name,
```

- [ ] **Step 7: Add network endpoints**

In `app/api/routes.py`, add after project endpoints:

```python
@router.get("/projects/{project_id}/networks", response_model=ProjectNetworksResponse)
async def list_project_networks_endpoint(project_id: str) -> ProjectNetworksResponse:
    try:
        return ProjectNetworksResponse(
            items=[
                _project_network_view(item)
                for item in project_network_service.list_networks(project_id)
            ]
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post("/projects/{project_id}/networks", response_model=ProjectNetworkView)
async def create_project_network_endpoint(
    project_id: str,
    body: ProjectNetworkPayload,
) -> ProjectNetworkView:
    try:
        return _project_network_view(
            project_network_service.create_network(project_id, body.name, body.docker_name)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.put("/projects/{project_id}/networks/{network_id}", response_model=ProjectNetworkView)
async def update_project_network_endpoint(
    project_id: str,
    network_id: str,
    body: ProjectNetworkPayload,
) -> ProjectNetworkView:
    try:
        return _project_network_view(
            project_network_service.update_network(
                project_id,
                network_id,
                body.name,
                body.docker_name,
            )
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.delete("/projects/{project_id}/networks/{network_id}")
async def delete_project_network_endpoint(project_id: str, network_id: str) -> dict:
    try:
        if not project_network_service.delete_network(project_id, network_id):
            raise HTTPException(status_code=404, detail="project network not found")
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return {"ok": True}
```

Update `_map_domain_error` so `"already exists"` and `"is used by service"` return 409:

```python
if "already exists" in message or "is used by service" in message:
    return HTTPException(status_code=409, detail=message)
```

- [ ] **Step 8: Update wiring exports**

In `app/deployments/wiring.py`, instantiate:

```python
project_network_repository = PostgresProjectNetworkRepository(SessionLocal)
project_network_service = ProjectNetworkService(
    project_network_repository,
    project_repository,
)
```

Pass `network_repository=project_network_repository` into `ServiceService`.

In `app/deployments/__init__.py`, export `ProjectNetworkService` and `project_network_service`.

- [ ] **Step 9: Run service API tests**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_deployments tests.test_postgres_storage -v
```

Expected: PASS for backend unit tests updated so far.

- [ ] **Step 10: Commit service network model**

```bash
git add app/deployments app/schemas/rest.py app/api/routes.py tests/test_deployments.py tests/test_postgres_storage.py
git commit -m "feat: connect services to project networks"
```

---

### Task 3: Deployment Network Ensure Step

**Files:**
- Modify: `app/deployments/runner.py`
- Test: `tests/test_deployments.py`

- [ ] **Step 1: Write failing runner tests**

Add this helper in `DeploymentServiceTests`:

```python
def create_networked_service(self):
    project = self.project_service.create_project("Joinup", "joinup services")
    network = self.network_service.create_network(project.id, "Joinup", "joinup")
    service = self.service_service.create_service(
        project_id=project.id,
        name="gateway",
        default_agent_id="agent-1",
        container_name="gateway",
        image_repository_id=self.image_repository.id,
        ports=["8080:8088"],
        network_id=network.id,
        restart_policy="always",
    )
    return project, service
```

Add:

```python
async def test_deployment_creates_missing_project_network_before_replacing_container(self):
    project, service = self.create_networked_service()
    self.executor.results = [
        FakeCommandResult(0, "pulled\n", ""),
        FakeCommandResult(0, "joinup\n", ""),
        FakeCommandResult(1, "", "not found\n"),
        FakeCommandResult(0, "new-id\n", ""),
        FakeCommandResult(0, "true\n", ""),
    ]

    deployment = self.deployment_service.start_deployment(project.id, service.id, "latest")
    deployment = await self.deployment_service.run_deployment_job(deployment.id)

    self.assertEqual(deployment.status, "Succeeded")
    self.assertEqual([step.name for step in deployment.steps[:3]], [
        "Pull image",
        "Ensure Docker network",
        "Inspect old container",
    ])
    self.assertEqual(
        deployment.steps[1].command,
        "docker network inspect joinup || docker network create --driver bridge joinup",
    )
    self.assertIn("--network joinup", deployment.steps[5].command)
```

Add:

```python
async def test_network_failure_does_not_remove_old_container(self):
    project, service = self.create_networked_service()
    self.executor.results = [
        FakeCommandResult(0, "pulled\n", ""),
        FakeCommandResult(1, "", "permission denied\n"),
    ]

    deployment = self.deployment_service.start_deployment(project.id, service.id, "latest")
    deployment = await self.deployment_service.run_deployment_job(deployment.id)

    self.assertEqual(deployment.status, "Failed")
    self.assertEqual([step.name for step in deployment.steps], [
        "Pull image",
        "Ensure Docker network",
    ])
    self.assertNotIn("docker stop gateway", self.executor.commands)
    self.assertNotIn("docker rm gateway", self.executor.commands)
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_deployments.DeploymentServiceTests.test_deployment_creates_missing_project_network_before_replacing_container \
  tests.test_deployments.DeploymentServiceTests.test_network_failure_does_not_remove_old_container -v
```

Expected: FAIL because the runner does not create networks or use `network_docker_name`.

- [ ] **Step 3: Add network ensure step**

In `app/deployments/runner.py`, after image pull succeeds and before inspecting the old container, add:

```python
if service.network_docker_name:
    result = await self._execute_step(
        deployment,
        "Ensure Docker network",
        self._docker_network_command(service.network_docker_name),
    )
    if result.exit_code != 0:
        deployment.status = "Failed"
        return
else:
    self._add_skipped_step(deployment, "Ensure Docker network")
```

Add:

```python
def _docker_network_command(self, docker_name: str) -> str:
    quoted = shlex.quote(docker_name)
    return (
        f"docker network inspect {quoted} || "
        f"docker network create --driver bridge {quoted}"
    )
```

In `_docker_run_command`, replace:

```python
if service.network:
    parts.extend(["--network", service.network])
```

with:

```python
if service.network_docker_name:
    parts.extend(["--network", service.network_docker_name])
```

- [ ] **Step 4: Update existing deployment step expectations**

Existing tests that assert exact deployment step names must include `Ensure Docker network` as skipped for services without a selected network:

```python
self.assertEqual([step.name for step in deployment.steps], [
    "Pull image",
    "Ensure Docker network",
    "Inspect old container",
    "Stop old container",
    "Remove old container",
    "Run new container",
    "Verify container running",
    "HTTP health check",
])
self.assertEqual(deployment.steps[1].status, "Skipped")
```

- [ ] **Step 5: Run deployment tests**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_deployments.DeploymentServiceTests -v
```

Expected: PASS.

- [ ] **Step 6: Commit deployment network ensure**

```bash
git add app/deployments/runner.py tests/test_deployments.py
git commit -m "feat: ensure docker network during deployment"
```

---

### Task 4: Frontend API and Form Model

**Files:**
- Modify: `frontend/src/api/deployments.ts`
- Modify: `frontend/src/features/services/config/model/serviceConfigForm.ts`
- Modify: `frontend/src/features/services/create/model/serviceCreateWizard.ts`
- Modify: `frontend/src/features/services/create/model/serviceCreateWizard.test.ts`

- [ ] **Step 1: Write failing frontend model tests**

In `frontend/src/features/services/create/model/serviceCreateWizard.test.ts`, update imports and add:

```ts
it('serializes selected project network id', () => {
  const form = createServiceConfigForm()
  Object.assign(form, {
    name: 'gateway',
    containerName: 'gateway',
    defaultAgentId: 'agent-1',
    imageRepositoryId: 'repo-1',
    networkId: 'network-1',
  })

  expect(serviceConfigFormToPayload(form)).toMatchObject({
    network_id: 'network-1',
  })
})

it('renders selected network in compose preview', () => {
  const form = createServiceConfigForm()
  Object.assign(form, {
    name: 'gateway',
    imageRepositoryName: 'registry.example.com/joinup/gateway',
    networkId: 'network-1',
    networkDockerName: 'joinup',
  })

  const preview = buildComposePreview(form)

  expect(preview).toContain('networks:')
  expect(preview).toContain('"joinup":')
})
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
cd frontend
npm test -- serviceCreateWizard.test.ts --run
```

Expected: FAIL because `networkId` and `networkDockerName` are not in the form model.

- [ ] **Step 3: Update frontend API types**

In `frontend/src/api/deployments.ts`, add:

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

Update `DockerService` and `ServicePayload`:

```ts
network_id: string
network_name: string
network_docker_name: string
```

For `ServicePayload`, include only:

```ts
network_id: string
```

Add API functions:

```ts
export async function fetchProjectNetworks(projectId: string): Promise<ProjectNetwork[]> {
  const { data } = await http.get<{ items: ProjectNetwork[] }>(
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

- [ ] **Step 4: Update service config form model**

In `ServiceConfigForm`, replace:

```ts
network: string
```

with:

```ts
networkId: string
networkName: string
networkDockerName: string
```

In defaults:

```ts
networkId: '',
networkName: '',
networkDockerName: '',
```

In `serviceConfigToForm`:

```ts
networkId: config?.network_id ?? '',
networkName: config && 'network_name' in config ? config.network_name ?? '' : '',
networkDockerName:
  config && 'network_docker_name' in config ? config.network_docker_name ?? '' : '',
```

In `serviceConfigFormToPayload`:

```ts
network_id: form.networkId.trim(),
```

- [ ] **Step 5: Update compose preview model**

In `buildComposePreview`, replace `form.network` usage with:

```ts
if (form.networkDockerName.trim()) {
  lines.push('    networks:')
  lines.push(`      - ${yamlString(form.networkDockerName.trim())}`)
  lines.push('networks:')
  lines.push(`  ${yamlString(form.networkDockerName.trim())}:`)
  lines.push('    driver: "bridge"')
}
```

- [ ] **Step 6: Run frontend model tests**

Run:

```bash
cd frontend
npm test -- serviceCreateWizard.test.ts --run
```

Expected: PASS.

- [ ] **Step 7: Commit frontend model changes**

```bash
git add frontend/src/api/deployments.ts frontend/src/features/services/config/model/serviceConfigForm.ts frontend/src/features/services/create/model/serviceCreateWizard.ts frontend/src/features/services/create/model/serviceCreateWizard.test.ts
git commit -m "feat: add project network frontend models"
```

---

### Task 5: Frontend Project Network UI and Service Selects

**Files:**
- Modify: `frontend/src/views/ProjectDetail.vue`
- Modify: `frontend/src/views/ServiceCreate.vue`
- Modify: `frontend/src/views/ServiceDetail.vue`
- Modify: `frontend/src/features/services/create/components/ServiceRuntimeStep.vue`
- Modify: `frontend/src/components/service-config/NetworkSection.vue`
- Modify: `frontend/src/components/service-tabs/ConfigTab.vue`

- [ ] **Step 1: Add network loading to service pages**

In `ServiceCreate.vue`, import `fetchProjectNetworks` and `ProjectNetwork`, add:

```ts
const networks = ref<ProjectNetwork[]>([])
```

Load networks with the project:

```ts
const [projectData, agentData, repositoryData, networkData] = await Promise.all([
  fetchProject(props.projectId),
  fetchAgents(),
  fetchImageRepositories(),
  fetchProjectNetworks(props.projectId),
])
networks.value = networkData
```

Add:

```ts
function syncSelectedNetwork() {
  const selected = networks.value.find((network) => network.id === form.networkId)
  form.networkName = selected?.name ?? ''
  form.networkDockerName = selected?.docker_name ?? ''
}

watch(() => form.networkId, syncSelectedNetwork)
```

Pass networks to `ServiceRuntimeStep`:

```vue
<ServiceRuntimeStep
  :form="form"
  :networks="networks"
  :disabled="loading || saving"
  ...
/>
```

In `ServiceDetail.vue`, import `fetchProjectNetworks` and `ProjectNetwork`, then add:

```ts
const networks = ref<ProjectNetwork[]>([])
```

Update the main `load` promise list:

```ts
const [projectData, serviceData, deploymentData, imageBuildData, agentData, networkData] = await Promise.all([
  fetchProject(props.projectId),
  fetchService(props.projectId, props.serviceId),
  fetchDeployments(props.projectId, props.serviceId),
  fetchImageBuilds(props.projectId, props.serviceId, imageBuildPage.value, IMAGE_BUILD_PAGE_SIZE),
  fetchAgents(),
  fetchProjectNetworks(props.projectId),
])
```

After `agents.value = agentData`, add:

```ts
networks.value = networkData
```

Pass networks into `ConfigTab`:

```vue
<ConfigTab
  :service="service"
  :agents="agents"
  :networks="networks"
  :editing-section="editingSection"
  :saving="savingService"
  :config-form="configForm"
  @start-edit="startEditSection"
  @cancel-edit="cancelEditSection"
  @save="submitConfigUpdate"
  @add-port="addPort"
  @remove-port="removePort"
  @add-env="addEnv"
  @remove-env="removeEnv"
  @add-volume="addVolume"
  @remove-volume="removeVolume"
/>
```

- [ ] **Step 2: Replace create-page network input**

In `ServiceRuntimeStep.vue`, import `ProjectNetwork`, update props:

```ts
defineProps<{
  form: ServiceConfigForm
  networks: ProjectNetwork[]
  disabled: boolean
}>()
```

Replace the Docker Network `ElInput` with:

```vue
<ElSelect v-model="form.networkId" clearable :disabled="disabled" placeholder="不使用项目网络">
  <ElOption label="不使用项目网络" value="" />
  <ElOption
    v-for="network in networks"
    :key="network.id"
    :label="`${network.name} / ${network.docker_name}`"
    :value="network.id"
  />
</ElSelect>
```

Add a short scope line below the select:

```vue
<small class="service-create-field-hint">仅支持同一 Agent 内的 Docker bridge 网络互通</small>
```

- [ ] **Step 3: Replace detail-page network section**

In `ConfigTab.vue`, import `ProjectNetwork`, add prop:

```ts
networks: ProjectNetwork[]
```

Pass it to `NetworkSection`:

```vue
<NetworkSection
  :service="service"
  :networks="networks"
  ...
/>
```

In `NetworkSection.vue`, update props:

```ts
import { ElButton, ElOption, ElSelect } from 'element-plus'
import type { ProjectNetwork } from '@/api/deployments'

defineProps<{
  service: DockerService
  networks: ProjectNetwork[]
  editing: boolean
  saving: boolean
  form: {
    networkId: string
    restartPolicy: string
  }
}>()
```

Display:

```vue
<span class="config-value">
  {{ service.network_name ? `${service.network_name} / ${service.network_docker_name}` : '-' }}
</span>
```

Edit:

```vue
<ElSelect v-model="form.networkId" clearable placeholder="不使用项目网络">
  <ElOption label="不使用项目网络" value="" />
  <ElOption
    v-for="network in networks"
    :key="network.id"
    :label="`${network.name} / ${network.docker_name}`"
    :value="network.id"
  />
</ElSelect>
```

- [ ] **Step 4: Add project network management to ProjectDetail**

In `ProjectDetail.vue`, import `ElDialog`, `ElForm`, `ElFormItem`, `ElInput`, `ElMessage`, and API functions. Add state:

```ts
const networks = ref<ProjectNetwork[]>([])
const networkDialogVisible = ref(false)
const editingNetwork = ref<ProjectNetwork | null>(null)
const networkForm = reactive({ name: '', docker_name: '' })
const savingNetwork = ref(false)
```

Update `load`:

```ts
const [projectData, serviceData, networkData] = await Promise.all([
  fetchProject(props.projectId),
  fetchServices(props.projectId),
  fetchProjectNetworks(props.projectId),
])
networks.value = networkData
```

Add:

```ts
function openCreateNetwork() {
  editingNetwork.value = null
  Object.assign(networkForm, { name: '', docker_name: '' })
  networkDialogVisible.value = true
}

function openEditNetwork(network: ProjectNetwork) {
  editingNetwork.value = network
  Object.assign(networkForm, {
    name: network.name,
    docker_name: network.docker_name,
  })
  networkDialogVisible.value = true
}

async function submitNetwork() {
  const payload = {
    name: networkForm.name.trim(),
    docker_name: networkForm.docker_name.trim(),
  }
  if (!payload.name || !payload.docker_name) {
    ElMessage.warning('网络名称和 Docker 网络名不能为空')
    return
  }
  savingNetwork.value = true
  try {
    if (editingNetwork.value) {
      await updateProjectNetwork(props.projectId, editingNetwork.value.id, payload)
    } else {
      await createProjectNetwork(props.projectId, payload)
    }
    networkDialogVisible.value = false
    await load()
    ElMessage.success('网络配置已保存')
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '保存网络配置失败')
  } finally {
    savingNetwork.value = false
  }
}

async function removeNetwork(network: ProjectNetwork) {
  try {
    await deleteProjectNetwork(props.projectId, network.id)
    await load()
    ElMessage.success('网络已删除')
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '删除网络失败')
  }
}
```

Add a network panel above services:

```vue
<section class="panel networks-panel">
  <div class="panel-head">
    <div>
      <h2>项目网络</h2>
      <p>Docker bridge 网络，同一网络内服务需部署在同一 Agent</p>
    </div>
    <el-button size="small" :icon="Plus" @click="openCreateNetwork">新建网络</el-button>
  </div>
  <div v-if="networks.length" class="network-list">
    <div v-for="network in networks" :key="network.id" class="network-row">
      <div>
        <strong>{{ network.name }}</strong>
        <span>{{ network.docker_name }} / bridge</span>
      </div>
      <div class="network-actions">
        <el-button size="small" @click="openEditNetwork(network)">编辑</el-button>
        <el-button size="small" type="danger" plain @click="removeNetwork(network)">删除</el-button>
      </div>
    </div>
  </div>
  <el-empty v-else description="暂无项目网络" :image-size="60" />
</section>
```

Add the dialog:

```vue
<el-dialog v-model="networkDialogVisible" :title="editingNetwork ? '编辑网络' : '新建网络'" width="420px">
  <el-form label-position="top">
    <el-form-item label="网络名称">
      <el-input v-model="networkForm.name" placeholder="Joinup" />
    </el-form-item>
    <el-form-item label="Docker 网络名">
      <el-input v-model="networkForm.docker_name" placeholder="joinup" />
    </el-form-item>
    <el-form-item label="Driver">
      <el-input model-value="bridge" disabled />
    </el-form-item>
  </el-form>
  <template #footer>
    <el-button @click="networkDialogVisible = false">取消</el-button>
    <el-button type="primary" :loading="savingNetwork" @click="submitNetwork">保存</el-button>
  </template>
</el-dialog>
```

- [ ] **Step 5: Run frontend checks**

Run:

```bash
cd frontend
npm test -- --run
npm run build
```

Expected: tests pass and production build succeeds.

- [ ] **Step 6: Commit frontend UI**

```bash
git add frontend/src
git commit -m "feat: manage project docker networks in ui"
```

---

### Task 6: Full Verification and Cleanup

**Files:**
- Review: all files touched by Tasks 1-5

- [ ] **Step 1: Search for obsolete free-text network usage**

Run:

```bash
rg -n "network\\b|network_id|networkName|networkDockerName" app frontend/src tests
```

Expected: backend service payloads and frontend forms use `network_id`; no service config form writes a free-text `network` payload.

- [ ] **Step 2: Run backend tests**

Run:

```bash
conda run -n devops-control-plane python -m unittest discover tests -v
```

Expected: PASS.

- [ ] **Step 3: Run frontend tests and build**

Run:

```bash
cd frontend
npm test -- --run
npm run build
```

Expected: PASS and build succeeds.

- [ ] **Step 4: Inspect git diff**

Run:

```bash
git diff --stat HEAD
git diff HEAD -- app/deployments/runner.py app/deployments/services.py app/api/routes.py frontend/src/views/ProjectDetail.vue
```

Expected: diff only contains Docker network support and related old free-text network removal.

- [ ] **Step 5: Commit cleanup edits**

When Step 1 or Step 4 produced cleanup edits, commit them:

```bash
git add app frontend/src tests
git commit -m "chore: clean up docker network integration"
```

When there are no cleanup edits, do not create an empty commit.
