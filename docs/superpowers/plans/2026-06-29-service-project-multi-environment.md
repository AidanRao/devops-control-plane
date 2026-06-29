# Service Project Multi Environment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add project-level environments so services can run separate environment-specific container configurations while builds remain service-level.

**Architecture:** Introduce project environments, project slugs, and service environment runtime configs in the backend domain, schema, repositories, and REST API. Runtime reads and deployments resolve a service environment by `?env=name` or project default environment, while image builds continue to use service-level build configuration. The frontend mirrors this split with service common config plus environment config, and moves environment switching into the runtime/config tabs.

**Tech Stack:** Python 3.11, FastAPI, SQLAlchemy Core, pytest/unittest, Vue 3, TypeScript, Element Plus, Vitest.

---

## File Map

Backend files:

- `app/db/schema.py`: add `project_environments`, `service_environments`, environment-aware `project_networks`; remove runtime columns from `services`; add `slug` to `projects`; add `environment_name` to `deployments`.
- `app/deployments/domain.py`: add `ProjectEnvironment`, `ServiceEnvironment`, update `Project`, `ProjectNetwork`, `DockerService`, and `Deployment`.
- `app/deployments/repositories.py`: add repository protocols and Postgres implementations for environments and service environments; update project, network, service, and deployment repositories.
- `app/deployments/services.py`: add naming helpers; implement project environment service; update project, network, service, deployment, and compose parsing behavior.
- `app/deployments/containers.py`: resolve service environment before container reads/actions; sample all enabled service environments.
- `app/deployments/runner.py`: run deployments from `ServiceEnvironment` runtime config and common service health config.
- `app/deployments/wiring.py` and `app/deployments/__init__.py`: wire new repositories/services.
- `app/schemas/rest.py`: add environment and service-environment payload/view schemas; split common service payload from runtime config payload.
- `app/api/routes.py`: add environment routes; update service, network, runtime, and deployment endpoints.
- `tests/test_deployments.py`: update and add service, environment, network, deployment tests.
- `tests/test_runtime_operations.py`: add runtime resolution tests where needed, keeping WebSocket operation tests intact.
- `tests/test_postgres_storage.py`: update storage expectations for changed tables if existing tests touch projects/services/networks.

Frontend files:

- `frontend/src/entities/project/model/types.ts`, `frontend/src/entities/project/api/projectApi.ts`: include `slug` and project environment API types.
- `frontend/src/entities/project-network/model/types.ts`, `frontend/src/entities/project-network/api/projectNetworkApi.ts`: represent logical name plus per-environment generated Docker names.
- `frontend/src/entities/service/model/types.ts`, `frontend/src/entities/service/api/serviceApi.ts`: split common service config and `ServiceEnvironment`.
- `frontend/src/entities/deployment/model/types.ts`, `frontend/src/entities/deployment/api/deploymentApi.ts`: add `environment_name`; create/fetch deployments with environment.
- `frontend/src/features/services/create/model/serviceCreateWizard.ts` and related tests: create service common config plus default environment config.
- `frontend/src/features/services/config/model/serviceConfigForm.ts` and config section components: split common and environment forms.
- `frontend/src/pages/service-detail/ui/ServiceDetailPage.vue`: tab/query state, environment selection, data loading.
- `frontend/src/widgets/service-detail/ui/tabs/*.vue`: overview/deploy/build/runtime/config tab restructuring.
- `frontend/src/pages/project-detail/ui/ProjectDetailPage.vue`: project environment and logical network management.
- `frontend/src/pages/service-detail/ui/ServiceDetailPage.test.ts`: update source-contract tests for new tabs and env query behavior.

Verification commands:

- Backend targeted: `conda run -n devops-control-plane pytest tests/test_deployments.py -q`
- Backend storage/runtime: `conda run -n devops-control-plane pytest tests/test_postgres_storage.py tests/test_runtime_operations.py -q`
- Backend full: `conda run -n devops-control-plane pytest -q`
- Frontend targeted: `cd frontend && npm test -- ServiceDetailPage.test.ts`
- Frontend full: `cd frontend && npm run build && npm test`

---

### Task 1: Backend Schema And Domain Model

**Files:**

- Modify: `app/db/schema.py`
- Modify: `app/deployments/domain.py`
- Modify: `tests/test_deployments.py`

- [ ] **Step 1: Write failing schema/domain tests**

Add these tests to `DeploymentServiceTests` in `tests/test_deployments.py`:

```python
def test_project_creation_creates_default_dev_environment_and_slug(self) -> None:
    project = self.project_service.create_project("Billing API", "core billing")

    environments = self.environment_service.list_environments(project.id)

    self.assertEqual(project.slug, "billing-api")
    self.assertEqual([item.name for item in environments], ["dev"])
    self.assertTrue(environments[0].is_default)


def test_project_environment_name_is_project_unique(self) -> None:
    project = self.project_service.create_project("Billing")
    self.environment_service.create_environment(project.id, "prod")

    with self.assertRaisesRegex(ValueError, "project environment already exists"):
        self.environment_service.create_environment(project.id, "prod")
```

Update `setUp()` to create `self.environment_repo` and `self.environment_service` after `self.project_repo`:

```python
from app.deployments.repositories import PostgresProjectEnvironmentRepository
from app.deployments.services import ProjectEnvironmentService

self.environment_repo = PostgresProjectEnvironmentRepository(self.session_factory)
self.environment_service = ProjectEnvironmentService(
    self.environment_repo,
    self.project_repo,
)
self.project_service = ProjectService(self.project_repo, self.environment_repo)
```

- [ ] **Step 2: Run the failing tests**

Run:

```bash
conda run -n devops-control-plane pytest tests/test_deployments.py::DeploymentServiceTests::test_project_creation_creates_default_dev_environment_and_slug tests/test_deployments.py::DeploymentServiceTests::test_project_environment_name_is_project_unique -q
```

Expected: tests fail because `Project.slug`, `ProjectEnvironment`, `PostgresProjectEnvironmentRepository`, and `ProjectEnvironmentService` do not exist.

- [ ] **Step 3: Update database schema**

In `app/db/schema.py`:

```python
projects = Table(
    "projects",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("name", String(100), nullable=False),
    Column("slug", String(120), nullable=False, unique=True),
    Column("description", Text, nullable=False, default=""),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

project_environments = Table(
    "project_environments",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("project_id", String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("name", String(80), nullable=False),
    Column("is_default", Boolean, nullable=False, default=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("project_id", "name"),
)
```

Change `project_networks` to include `environment_name` and remove global `docker_name` uniqueness:

```python
project_networks = Table(
    "project_networks",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("project_id", String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("environment_name", String(80), nullable=False),
    Column("name", String(100), nullable=False),
    Column("docker_name", String(200), nullable=False),
    Column("driver", String(40), nullable=False, default="bridge"),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("project_id", "environment_name", "name"),
    UniqueConstraint("project_id", "environment_name", "docker_name"),
)
```

Replace runtime columns on `services` with common service columns only:

```python
services = Table(
    "services",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("project_id", String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("name", String(100), nullable=False),
    Column("image_repository_id", String(64), ForeignKey("image_repositories.id", ondelete="RESTRICT"), nullable=False, index=True),
    Column("build_enabled", Boolean, nullable=False, default=False),
    Column("build_agent_id", String(200), nullable=False, default=""),
    Column("git_repository", Text, nullable=False, default=""),
    Column("default_git_branch", String(300), nullable=False, default="main"),
    Column("dockerfile_path", Text, nullable=False, default="Dockerfile"),
    Column("build_context_dir", Text, nullable=False, default="."),
    Column("multi_platform_build_enabled", Boolean, nullable=False, default=False),
    Column("build_platforms", JSON, nullable=False, default=list),
    Column("build_timeout_minutes", Integer, nullable=False, default=10),
    Column("health_check_port", Integer, nullable=False, default=0),
    Column("health_check_path", Text, nullable=False, default="/"),
    Column("health_check_timeout_seconds", Integer, nullable=False),
    Column("health_check_interval_seconds", Integer, nullable=False),
    Column("health_check_retries", Integer, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
```

Add service environments and replace `service_networks` with environment ownership:

```python
service_environments = Table(
    "service_environments",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("project_id", String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("service_id", String(64), ForeignKey("services.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("environment_name", String(80), nullable=False),
    Column("agent_id", String(200), nullable=False),
    Column("container_base_name", String(200), nullable=False),
    Column("container_name", String(300), nullable=False),
    Column("ports", JSON, nullable=False, default=list),
    Column("env", JSON, nullable=False, default=dict),
    Column("volumes", JSON, nullable=False, default=list),
    Column("memory_limit_mb", Integer, nullable=False, default=0),
    Column("cpu_limit", Float, nullable=False, default=0),
    Column("restart_policy", String(80), nullable=False, default="unless-stopped"),
    Column("enabled", Boolean, nullable=False, default=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("service_id", "environment_name"),
)

service_environment_networks = Table(
    "service_environment_networks",
    metadata,
    Column("service_environment_id", String(64), ForeignKey("service_environments.id", ondelete="CASCADE"), primary_key=True),
    Column("network_id", String(64), ForeignKey("project_networks.id", ondelete="CASCADE"), primary_key=True),
    Column("position", Integer, nullable=False, default=0),
)
```

Add `environment_name` to `deployments`:

```python
Column("environment_name", String(80), nullable=False),
```

- [ ] **Step 4: Update domain dataclasses**

In `app/deployments/domain.py`, update/add these dataclasses:

```python
@dataclass
class Project:
    id: str
    name: str
    slug: str
    description: str = ""
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)


@dataclass
class ProjectEnvironment:
    id: str
    project_id: str
    name: str
    is_default: bool = False
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)


@dataclass
class ProjectNetwork:
    id: str
    project_id: str
    environment_name: str
    name: str
    docker_name: str
    driver: str = "bridge"
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)


@dataclass
class ServiceEnvironment:
    id: str
    project_id: str
    service_id: str
    environment_name: str
    agent_id: str
    container_base_name: str
    container_name: str
    ports: List[str] = field(default_factory=list)
    env: Dict[str, str] = field(default_factory=dict)
    volumes: List[str] = field(default_factory=list)
    network_ids: List[str] = field(default_factory=list)
    networks: List[ProjectNetwork] = field(default_factory=list)
    memory_limit_mb: int = 0
    cpu_limit: float = 0
    restart_policy: str = "unless-stopped"
    enabled: bool = True
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
```

Update `DockerService` so it contains common config and attached environment data:

```python
@dataclass
class DockerService:
    id: str
    project_id: str
    name: str
    image_repository_id: str
    image_repository: str = ""
    build_enabled: bool = False
    build_agent_id: str = ""
    git_repository: str = ""
    default_git_branch: str = "main"
    dockerfile_path: str = "Dockerfile"
    build_context_dir: str = "."
    multi_platform_build_enabled: bool = False
    build_platforms: List[str] = field(default_factory=list)
    build_timeout_minutes: int = 10
    health_check_port: int = 0
    health_check_path: str = "/"
    health_check_timeout_seconds: int = 5
    health_check_interval_seconds: int = 2
    health_check_retries: int = 5
    environments: List[ServiceEnvironment] = field(default_factory=list)
    project_environments: List[ProjectEnvironment] = field(default_factory=list)
    default_environment_name: str = "dev"
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
```

Update `Deployment`:

```python
@dataclass
class Deployment:
    id: str
    project_id: str
    service_id: str
    environment_name: str
    target_agent_id: str
    container_name: str
    image_tag: str
    resolved_image: str
    status: str = "Pending"
    steps: List[DeploymentStep] = field(default_factory=list)
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
```

- [ ] **Step 5: Run tests and commit**

Run:

```bash
conda run -n devops-control-plane pytest tests/test_deployments.py::DeploymentServiceTests::test_project_creation_creates_default_dev_environment_and_slug tests/test_deployments.py::DeploymentServiceTests::test_project_environment_name_is_project_unique -q
```

Expected: tests still fail until Task 2 repositories/services exist, but import errors for schema/domain should be resolved.

Commit after Task 2 passes these tests.

---

### Task 2: Environment Repositories And Project Service

**Files:**

- Modify: `app/deployments/repositories.py`
- Modify: `app/deployments/services.py`
- Modify: `app/deployments/wiring.py`
- Modify: `app/deployments/__init__.py`
- Modify: `tests/test_deployments.py`

- [ ] **Step 1: Add repository protocol and implementation**

In `app/deployments/repositories.py`, import the new tables and domain classes:

```python
from ..db.schema import project_environments, service_environment_networks, service_environments
from .domain import ProjectEnvironment, ServiceEnvironment
```

Add protocol:

```python
class ProjectEnvironmentRepository(Protocol):
    def list_environments(self, project_id: str) -> List[ProjectEnvironment]:
        ...

    def get_environment(self, project_id: str, name: str) -> Optional[ProjectEnvironment]:
        ...

    def get_default_environment(self, project_id: str) -> Optional[ProjectEnvironment]:
        ...

    def save_environment(self, environment: ProjectEnvironment) -> ProjectEnvironment:
        ...

    def delete_environment(self, project_id: str, name: str) -> bool:
        ...
```

Add implementation:

```python
class PostgresProjectEnvironmentRepository:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def list_environments(self, project_id: str) -> List[ProjectEnvironment]:
        stmt = (
            select(project_environments)
            .where(project_environments.c.project_id == project_id)
            .order_by(project_environments.c.is_default.desc(), project_environments.c.name)
        )
        with self.session_factory() as session:
            return [self._environment(row) for row in session.execute(stmt).mappings().all()]

    def get_environment(self, project_id: str, name: str) -> Optional[ProjectEnvironment]:
        with self.session_factory() as session:
            row = session.execute(
                select(project_environments)
                .where(project_environments.c.project_id == project_id)
                .where(project_environments.c.name == name)
            ).mappings().first()
            return self._environment(row) if row else None

    def get_default_environment(self, project_id: str) -> Optional[ProjectEnvironment]:
        with self.session_factory() as session:
            row = session.execute(
                select(project_environments)
                .where(project_environments.c.project_id == project_id)
                .where(project_environments.c.is_default.is_(True))
            ).mappings().first()
            return self._environment(row) if row else None

    def save_environment(self, environment: ProjectEnvironment) -> ProjectEnvironment:
        environment.updated_at = utcnow()
        with self.session_factory.begin() as session:
            existing_created_at = session.execute(
                select(project_environments.c.created_at)
                .where(project_environments.c.id == environment.id)
            ).scalar_one_or_none()
            if environment.is_default:
                session.execute(
                    project_environments.update()
                    .where(project_environments.c.project_id == environment.project_id)
                    .values(is_default=False)
                )
            values = {
                "project_id": environment.project_id,
                "name": environment.name,
                "is_default": environment.is_default,
                "updated_at": environment.updated_at,
            }
            if existing_created_at is None:
                session.execute(
                    project_environments.insert().values(
                        id=environment.id,
                        created_at=environment.created_at,
                        **values,
                    )
                )
            else:
                environment.created_at = existing_created_at
                session.execute(
                    project_environments.update()
                    .where(project_environments.c.id == environment.id)
                    .values(**values)
                )
        return environment

    def delete_environment(self, project_id: str, name: str) -> bool:
        with self.session_factory.begin() as session:
            row = session.execute(
                select(project_environments.c.id)
                .where(project_environments.c.project_id == project_id)
                .where(project_environments.c.name == name)
            ).first()
            if row is None:
                return False
            session.execute(
                delete(project_environments)
                .where(project_environments.c.project_id == project_id)
                .where(project_environments.c.name == name)
            )
            return True

    def _environment(self, row) -> ProjectEnvironment:
        return ProjectEnvironment(
            id=row["id"],
            project_id=row["project_id"],
            name=row["name"],
            is_default=bool(row["is_default"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
```

- [ ] **Step 2: Update project repository**

In `PostgresProjectRepository.save_project()`, include `slug`:

```python
session.execute(
    projects.insert().values(
        id=project.id,
        name=project.name,
        slug=project.slug,
        description=project.description,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )
)
```

In `_project()`:

```python
return Project(
    id=row["id"],
    name=row["name"],
    slug=row["slug"],
    description=row["description"],
    created_at=row["created_at"],
    updated_at=row["updated_at"],
)
```

- [ ] **Step 3: Add naming helpers and project environment service**

In `app/deployments/services.py`, add helpers near the top:

```python
import re


def slugify_name(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9-]+", "-", str(value or "").strip().lower())
    cleaned = re.sub(r"-+", "-", cleaned).strip("-")
    if not cleaned:
        raise ValueError("name must contain letters or numbers")
    return cleaned


def make_container_name(project_slug: str, environment_name: str, container_base_name: str) -> str:
    return "_".join(
        [
            slugify_name(project_slug).replace("-", "_"),
            slugify_name(environment_name).replace("-", "_"),
            slugify_name(container_base_name).replace("-", "_"),
        ]
    )


def make_network_docker_name(project_slug: str, environment_name: str, network_name: str) -> str:
    return "_".join(
        [
            slugify_name(project_slug).replace("-", "_"),
            slugify_name(environment_name).replace("-", "_"),
            slugify_name(network_name).replace("-", "_"),
        ]
    )
```

Change `ProjectService.__init__()` and `create_project()`:

```python
class ProjectService:
    def __init__(
        self,
        repository: ProjectRepository,
        environment_repository: ProjectEnvironmentRepository,
    ) -> None:
        self.repository = repository
        self.environment_repository = environment_repository

    def create_project(self, name: str, description: str = "") -> Project:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("project name is required")
        project = Project(
            id=str(uuid.uuid4()),
            name=clean_name,
            slug=slugify_name(clean_name),
            description=description.strip(),
        )
        saved = self.repository.save_project(project)
        self.environment_repository.save_environment(
            ProjectEnvironment(
                id=str(uuid.uuid4()),
                project_id=saved.id,
                name="dev",
                is_default=True,
            )
        )
        return saved
```

Add `ProjectEnvironmentService`:

```python
class ProjectEnvironmentService:
    def __init__(
        self,
        repository: ProjectEnvironmentRepository,
        project_repository: ProjectRepository,
    ) -> None:
        self.repository = repository
        self.project_repository = project_repository

    def list_environments(self, project_id: str) -> List[ProjectEnvironment]:
        self._require_project(project_id)
        return self.repository.list_environments(project_id)

    def get_default_environment(self, project_id: str) -> ProjectEnvironment:
        self._require_project(project_id)
        environment = self.repository.get_default_environment(project_id)
        if environment is None:
            raise ValueError("project default environment is required")
        return environment

    def create_environment(self, project_id: str, name: str) -> ProjectEnvironment:
        self._require_project(project_id)
        clean_name = slugify_name(name)
        if self.repository.get_environment(project_id, clean_name) is not None:
            raise ValueError("project environment already exists")
        return self.repository.save_environment(
            ProjectEnvironment(
                id=str(uuid.uuid4()),
                project_id=project_id,
                name=clean_name,
                is_default=False,
            )
        )

    def set_default_environment(self, project_id: str, name: str) -> ProjectEnvironment:
        self._require_project(project_id)
        environment = self.repository.get_environment(project_id, slugify_name(name))
        if environment is None:
            raise KeyError("project environment not found")
        environment.is_default = True
        return self.repository.save_environment(environment)

    def delete_environment(self, project_id: str, name: str) -> bool:
        environment = self.repository.get_environment(project_id, slugify_name(name))
        if environment is None:
            return False
        if environment.is_default:
            raise ValueError("default environment cannot be deleted")
        return self.repository.delete_environment(project_id, environment.name)

    def _require_project(self, project_id: str) -> None:
        if self.project_repository.get_project(project_id) is None:
            raise KeyError("project not found")
```

- [ ] **Step 4: Wire new services**

In `app/deployments/wiring.py`, instantiate:

```python
project_environment_repository = PostgresProjectEnvironmentRepository(SessionLocal)
project_service = ProjectService(project_repository, project_environment_repository)
project_environment_service = ProjectEnvironmentService(
    project_environment_repository,
    project_repository,
)
```

In `app/deployments/__init__.py`, export `project_environment_service`.

- [ ] **Step 5: Run tests**

Run:

```bash
conda run -n devops-control-plane pytest tests/test_deployments.py::DeploymentServiceTests::test_project_creation_creates_default_dev_environment_and_slug tests/test_deployments.py::DeploymentServiceTests::test_project_environment_name_is_project_unique -q
```

Expected: both tests pass.

- [ ] **Step 6: Commit**

Run:

```bash
git add app/db/schema.py app/deployments/domain.py app/deployments/repositories.py app/deployments/services.py app/deployments/wiring.py app/deployments/__init__.py tests/test_deployments.py
git commit -m "feat: add project environments"
```

---

### Task 3: Service Environment Repository And Service Creation

**Files:**

- Modify: `app/deployments/repositories.py`
- Modify: `app/deployments/services.py`
- Modify: `tests/test_deployments.py`

- [ ] **Step 1: Write failing service environment tests**

Add tests:

```python
def test_create_service_creates_default_environment_config(self) -> None:
    project = self.project_service.create_project("Billing")
    service = self.service_service.create_service(
        project_id=project.id,
        name="api",
        agent_id="agent-1",
        container_base_name="api",
        image_repository_id=self.image_repository.id,
        ports=["8080:80"],
        env={"APP_ENV": "dev"},
        restart_policy="always",
    )

    self.assertEqual(service.default_environment_name, "dev")
    self.assertEqual(len(service.environments), 1)
    environment = service.environments[0]
    self.assertEqual(environment.environment_name, "dev")
    self.assertEqual(environment.agent_id, "agent-1")
    self.assertEqual(environment.container_base_name, "api")
    self.assertEqual(environment.container_name, "billing_dev_api")
    self.assertEqual(environment.ports, ["8080:80"])
    self.assertEqual(environment.env, {"APP_ENV": "dev"})


def test_enable_non_default_environment_copies_default_config(self) -> None:
    project, service = self.create_service()
    self.environment_service.create_environment(project.id, "prod")

    prod = self.service_service.enable_environment(project.id, service.id, "prod")

    self.assertEqual(prod.environment_name, "prod")
    self.assertEqual(prod.agent_id, "agent-1")
    self.assertEqual(prod.container_base_name, "billing-api")
    self.assertEqual(prod.container_name, "billing_prod_billing_api")
    self.assertEqual(prod.ports, ["8080:80"])
```

Update helper `create_service()` to use the new payload names:

```python
service = self.service_service.create_service(
    project_id=project.id,
    name="api",
    agent_id="agent-1",
    container_base_name="billing-api",
    image_repository_id=self.image_repository.id,
    ports=["8080:80"],
    env={"APP_ENV": "prod"},
    volumes=["/data/billing:/app/data"],
    restart_policy="always",
)
```

- [ ] **Step 2: Run failing tests**

Run:

```bash
conda run -n devops-control-plane pytest tests/test_deployments.py::DeploymentServiceTests::test_create_service_creates_default_environment_config tests/test_deployments.py::DeploymentServiceTests::test_enable_non_default_environment_copies_default_config -q
```

Expected: tests fail because `ServiceEnvironmentRepository`, `agent_id` creation payload, and `enable_environment()` are not implemented.

- [ ] **Step 3: Add service environment repository**

In `app/deployments/repositories.py`, add protocol:

```python
class ServiceEnvironmentRepository(Protocol):
    def list_environments(self, service_id: str) -> List[ServiceEnvironment]:
        ...

    def list_enabled(self) -> List[ServiceEnvironment]:
        ...

    def get_environment(self, service_id: str, environment_name: str) -> Optional[ServiceEnvironment]:
        ...

    def save_environment(self, environment: ServiceEnvironment) -> ServiceEnvironment:
        ...

    def delete_environment(self, service_environment_id: str) -> bool:
        ...

    def count_by_project_environment(self, project_id: str, environment_name: str) -> int:
        ...
```

Add implementation methods using `service_environments` and `service_environment_networks`. The save method must replace network join rows in order:

```python
def save_environment(self, environment: ServiceEnvironment) -> ServiceEnvironment:
    environment.updated_at = utcnow()
    with self.session_factory.begin() as session:
        existing_created_at = session.execute(
            select(service_environments.c.created_at)
            .where(service_environments.c.id == environment.id)
        ).scalar_one_or_none()
        values = {
            "project_id": environment.project_id,
            "service_id": environment.service_id,
            "environment_name": environment.environment_name,
            "agent_id": environment.agent_id,
            "container_base_name": environment.container_base_name,
            "container_name": environment.container_name,
            "ports": environment.ports,
            "env": environment.env,
            "volumes": environment.volumes,
            "memory_limit_mb": int(environment.memory_limit_mb or 0),
            "cpu_limit": float(environment.cpu_limit or 0),
            "restart_policy": environment.restart_policy,
            "enabled": bool(environment.enabled),
            "updated_at": environment.updated_at,
        }
        if existing_created_at is None:
            session.execute(
                service_environments.insert().values(
                    id=environment.id,
                    created_at=environment.created_at,
                    **values,
                )
            )
        else:
            environment.created_at = existing_created_at
            session.execute(
                service_environments.update()
                .where(service_environments.c.id == environment.id)
                .values(**values)
            )
        session.execute(
            delete(service_environment_networks)
            .where(service_environment_networks.c.service_environment_id == environment.id)
        )
        for position, network_id in enumerate(environment.network_ids):
            session.execute(
                service_environment_networks.insert().values(
                    service_environment_id=environment.id,
                    network_id=network_id,
                    position=position,
                )
            )
    return environment
```

The `_environment()` mapper must attach ordered networks:

```python
return ServiceEnvironment(
    id=row["id"],
    project_id=row["project_id"],
    service_id=row["service_id"],
    environment_name=row["environment_name"],
    agent_id=row["agent_id"],
    container_base_name=row["container_base_name"],
    container_name=row["container_name"],
    ports=list(row["ports"] or []),
    env=dict(row["env"] or {}),
    volumes=list(row["volumes"] or []),
    network_ids=[network.id for network in networks],
    networks=networks,
    memory_limit_mb=int(row["memory_limit_mb"] or 0),
    cpu_limit=float(row["cpu_limit"] or 0),
    restart_policy=row["restart_policy"] or "unless-stopped",
    enabled=bool(row["enabled"]),
    created_at=row["created_at"],
    updated_at=row["updated_at"],
)
```

- [ ] **Step 4: Update service repository**

Remove all runtime config fields from `PostgresServiceRepository.save_service()` and `_service()`. Attach service environments and project environment metadata in service layer, not the repository:

```python
def _service(self, row) -> DockerService:
    return DockerService(
        id=row["id"],
        project_id=row["project_id"],
        name=row["name"],
        image_repository_id=row["image_repository_id"],
        build_enabled=bool(row["build_enabled"]),
        build_agent_id=row["build_agent_id"] or "",
        git_repository=row["git_repository"] or "",
        default_git_branch=row["default_git_branch"] or "main",
        dockerfile_path=row["dockerfile_path"] or "Dockerfile",
        build_context_dir=row["build_context_dir"] or ".",
        multi_platform_build_enabled=bool(row["multi_platform_build_enabled"] or False),
        build_platforms=list(row["build_platforms"] or []),
        build_timeout_minutes=int(row["build_timeout_minutes"] or 10),
        health_check_port=row["health_check_port"] or 0,
        health_check_path=row["health_check_path"] or "/",
        health_check_timeout_seconds=row["health_check_timeout_seconds"],
        health_check_interval_seconds=row["health_check_interval_seconds"],
        health_check_retries=row["health_check_retries"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )
```

- [ ] **Step 5: Update ServiceService constructor and creation**

Inject `environment_repository`, `service_environment_repository`, and `project_network_repository`.

In `create_service()`, build common service first, then default environment:

```python
default_environment = self.environment_repository.get_default_environment(project_id)
if default_environment is None:
    raise ValueError("project default environment is required")
project = self._require_project(project_id)
service = DockerService(
    id=str(uuid.uuid4()),
    project_id=project_id,
    name=str(values.get("name") or "").strip(),
    image_repository_id=str(values.get("image_repository_id") or "").strip(),
    build_enabled=bool(values.get("build_enabled") or False),
    build_agent_id=str(values.get("build_agent_id") or "").strip(),
    git_repository=str(values.get("git_repository") or "").strip(),
    default_git_branch=str(values.get("default_git_branch") or "main").strip() or "main",
    dockerfile_path=str(values.get("dockerfile_path") or "Dockerfile").strip() or "Dockerfile",
    build_context_dir=str(values.get("build_context_dir") or ".").strip() or ".",
    multi_platform_build_enabled=bool(values.get("multi_platform_build_enabled") or False),
    build_platforms=list(values.get("build_platforms") or []),
    build_timeout_minutes=int(values.get("build_timeout_minutes") or 10),
    health_check_port=int(values.get("health_check_port") or 0),
    health_check_path=str(values.get("health_check_path") or "/").strip(),
    health_check_timeout_seconds=int(values.get("health_check_timeout_seconds") or 5),
    health_check_interval_seconds=int(values.get("health_check_interval_seconds") or 2),
    health_check_retries=int(values.get("health_check_retries") or 5),
)
self._validate_common_service(service)
saved = self.repository.save_service(service)
environment = self._build_service_environment(
    project=project,
    service=saved,
    environment_name=default_environment.name,
    values=values,
)
self.service_environment_repository.save_environment(environment)
return self._attach_service_details(saved)
```

Implement `_build_service_environment()`:

```python
def _build_service_environment(self, project: Project, service: DockerService, environment_name: str, values: object) -> ServiceEnvironment:
    container_base_name = str(values.get("container_base_name") or service.name).strip()
    environment = ServiceEnvironment(
        id=str(uuid.uuid4()),
        project_id=project.id,
        service_id=service.id,
        environment_name=environment_name,
        agent_id=str(values.get("agent_id") or "").strip(),
        container_base_name=container_base_name,
        container_name=make_container_name(project.slug, environment_name, container_base_name),
        ports=list(values.get("ports") or []),
        env=dict(values.get("env") or {}),
        volumes=list(values.get("volumes") or []),
        network_ids=[str(item).strip() for item in list(values.get("network_ids") or [])],
        memory_limit_mb=int(values.get("memory_limit_mb") or 0),
        cpu_limit=float(values.get("cpu_limit") or 0),
        restart_policy=str(values.get("restart_policy") or "unless-stopped").strip(),
        enabled=True,
    )
    self._validate_service_environment(environment)
    return environment
```

Implement `enable_environment()`:

```python
def enable_environment(self, project_id: str, service_id: str, environment_name: str) -> ServiceEnvironment:
    project = self._require_project(project_id)
    service = self._require_service(project_id, service_id)
    target_environment = self.environment_repository.get_environment(project_id, slugify_name(environment_name))
    if target_environment is None:
        raise KeyError("project environment not found")
    existing = self.service_environment_repository.get_environment(service_id, target_environment.name)
    if existing is not None:
        existing.enabled = True
        return self.service_environment_repository.save_environment(existing)
    default_environment = self.environment_repository.get_default_environment(project_id)
    if default_environment is None:
        raise ValueError("project default environment is required")
    source = self.service_environment_repository.get_environment(service_id, default_environment.name)
    if source is None:
        raise ValueError("service default environment is required")
    copy = ServiceEnvironment(
        id=str(uuid.uuid4()),
        project_id=project_id,
        service_id=service_id,
        environment_name=target_environment.name,
        agent_id=source.agent_id,
        container_base_name=source.container_base_name,
        container_name=make_container_name(project.slug, target_environment.name, source.container_base_name),
        ports=list(source.ports),
        env=dict(source.env),
        volumes=list(source.volumes),
        network_ids=[],
        memory_limit_mb=source.memory_limit_mb,
        cpu_limit=source.cpu_limit,
        restart_policy=source.restart_policy,
        enabled=True,
    )
    self._validate_service_environment(copy)
    return self.service_environment_repository.save_environment(copy)
```

- [ ] **Step 6: Run tests**

Run:

```bash
conda run -n devops-control-plane pytest tests/test_deployments.py::DeploymentServiceTests::test_create_service_creates_default_environment_config tests/test_deployments.py::DeploymentServiceTests::test_enable_non_default_environment_copies_default_config -q
```

Expected: both pass.

- [ ] **Step 7: Commit**

Run:

```bash
git add app/deployments/repositories.py app/deployments/services.py tests/test_deployments.py
git commit -m "feat: add service environment configs"
```

---

### Task 4: Environment-Aware Networks

**Files:**

- Modify: `app/deployments/services.py`
- Modify: `app/deployments/repositories.py`
- Modify: `tests/test_deployments.py`

- [ ] **Step 1: Write failing network tests**

Add:

```python
def test_logical_network_creates_environment_networks(self) -> None:
    project = self.project_service.create_project("Billing")
    self.environment_service.create_environment(project.id, "prod")

    networks = self.network_service.create_network(project.id, "backend")

    self.assertEqual([(item.environment_name, item.name, item.docker_name) for item in networks], [
        ("dev", "backend", "billing_dev_backend"),
        ("prod", "backend", "billing_prod_backend"),
    ])


def test_new_environment_gets_existing_logical_networks(self) -> None:
    project = self.project_service.create_project("Billing")
    self.network_service.create_network(project.id, "backend")

    self.environment_service.create_environment(project.id, "prod")

    networks = self.network_service.list_networks(project.id)
    self.assertIn(("prod", "backend", "billing_prod_backend"), [
        (item.environment_name, item.name, item.docker_name) for item in networks
    ])
```

- [ ] **Step 2: Run failing tests**

Run:

```bash
conda run -n devops-control-plane pytest tests/test_deployments.py::DeploymentServiceTests::test_logical_network_creates_environment_networks tests/test_deployments.py::DeploymentServiceTests::test_new_environment_gets_existing_logical_networks -q
```

Expected: tests fail because network service still expects user-supplied `docker_name` and environment creation does not sync logical networks.

- [ ] **Step 3: Update network repository**

Add methods to `ProjectNetworkRepository`:

```python
def list_logical_names(self, project_id: str) -> List[str]:
    ...

def list_networks_for_environment(self, project_id: str, environment_name: str) -> List[ProjectNetwork]:
    ...

def find_by_logical_name(self, project_id: str, environment_name: str, name: str) -> Optional[ProjectNetwork]:
    ...
```

Implement `list_logical_names()`:

```python
def list_logical_names(self, project_id: str) -> List[str]:
    with self.session_factory() as session:
        rows = session.execute(
            select(project_networks.c.name)
            .where(project_networks.c.project_id == project_id)
            .distinct()
            .order_by(project_networks.c.name)
        ).all()
        return [row[0] for row in rows]
```

Update `_network()` to include `environment_name`.

- [ ] **Step 4: Update ProjectNetworkService**

Change `create_network()` to accept only logical name and create one row per project environment:

```python
def create_network(self, project_id: str, name: str) -> List[ProjectNetwork]:
    project = self._require_project(project_id)
    clean_name = slugify_name(name)
    environments = self.environment_repository.list_environments(project_id)
    if not environments:
        raise ValueError("project environment is required")
    created: List[ProjectNetwork] = []
    for environment in environments:
        if self.repository.find_by_logical_name(project_id, environment.name, clean_name):
            raise ValueError("project network already exists")
        network = ProjectNetwork(
            id=str(uuid.uuid4()),
            project_id=project_id,
            environment_name=environment.name,
            name=clean_name,
            docker_name=make_network_docker_name(project.slug, environment.name, clean_name),
            driver="bridge",
        )
        created.append(self.repository.save_network(network))
    return created
```

Add sync method:

```python
def ensure_environment_networks(self, project_id: str, environment_name: str) -> None:
    project = self._require_project(project_id)
    for name in self.repository.list_logical_names(project_id):
        if self.repository.find_by_logical_name(project_id, environment_name, name):
            continue
        self.repository.save_network(
            ProjectNetwork(
                id=str(uuid.uuid4()),
                project_id=project_id,
                environment_name=environment_name,
                name=name,
                docker_name=make_network_docker_name(project.slug, environment_name, name),
                driver="bridge",
            )
        )
```

Call `network_service.ensure_environment_networks()` from `ProjectEnvironmentService.create_environment()` by injecting an optional callback:

```python
def __init__(..., on_environment_created: Callable[[str, str], None] | None = None) -> None:
    self.on_environment_created = on_environment_created
```

After saving the environment:

```python
saved = self.repository.save_environment(...)
if self.on_environment_created is not None:
    self.on_environment_created(project_id, saved.name)
return saved
```

- [ ] **Step 5: Run tests**

Run:

```bash
conda run -n devops-control-plane pytest tests/test_deployments.py::DeploymentServiceTests::test_logical_network_creates_environment_networks tests/test_deployments.py::DeploymentServiceTests::test_new_environment_gets_existing_logical_networks -q
```

Expected: pass.

- [ ] **Step 6: Commit**

Run:

```bash
git add app/deployments/repositories.py app/deployments/services.py tests/test_deployments.py
git commit -m "feat: generate environment networks"
```

---

### Task 5: Deployment Uses Environment Config

**Files:**

- Modify: `app/deployments/services.py`
- Modify: `app/deployments/repositories.py`
- Modify: `app/deployments/runner.py`
- Modify: `tests/test_deployments.py`

- [ ] **Step 1: Write failing deployment tests**

Add:

```python
def test_deployment_requires_enabled_environment(self) -> None:
    project, service = self.create_service()
    self.environment_service.create_environment(project.id, "prod")

    with self.assertRaisesRegex(ValueError, "service environment is not enabled"):
        self.deployment_service.start_deployment(project.id, service.id, "prod", "v1")


def test_deployment_uses_service_environment_snapshot(self) -> None:
    project, service = self.create_service()

    deployment = self.deployment_service.start_deployment(project.id, service.id, "dev", "v1")

    self.assertEqual(deployment.environment_name, "dev")
    self.assertEqual(deployment.target_agent_id, "agent-1")
    self.assertEqual(deployment.container_name, "billing_dev_billing_api")
    self.assertEqual(deployment.image_tag, "v1")
```

- [ ] **Step 2: Run failing tests**

Run:

```bash
conda run -n devops-control-plane pytest tests/test_deployments.py::DeploymentServiceTests::test_deployment_requires_enabled_environment tests/test_deployments.py::DeploymentServiceTests::test_deployment_uses_service_environment_snapshot -q
```

Expected: fail because `start_deployment()` does not accept environment and deployments do not store `environment_name`.

- [ ] **Step 3: Update deployment repository**

Add `environment_name` to `DeploymentRepository.create_deployment()` protocol and implementation:

```python
def create_deployment(
    self,
    project_id: str,
    service_id: str,
    environment_name: str,
    target_agent_id: str,
    container_name: str,
    image_tag: str,
    resolved_image: str,
    status: str = "Pending",
) -> Deployment:
```

Persist and map `environment_name` in `save_deployment()` and `_deployment_with_steps()`.

Allow filtering in `list_deployments()`:

```python
def list_deployments(self, project_id: Optional[str] = None, service_id: Optional[str] = None, environment_name: Optional[str] = None) -> List[Deployment]:
    ...
    if environment_name is not None:
        stmt = stmt.where(deployments.c.environment_name == environment_name)
```

- [ ] **Step 4: Update DeploymentService**

Change signature:

```python
def start_deployment(
    self,
    project_id: str,
    service_id: str,
    environment_name: str,
    image_tag: str,
) -> Deployment:
```

Resolve service environment:

```python
service_environment = self.service_environment_repository.get_environment(service_id, slugify_name(environment_name))
if service_environment is None or not service_environment.enabled:
    raise ValueError("service environment is not enabled")
if self.repository.find_active(service_environment.agent_id, service_environment.container_name):
    raise ValueError("deployment already running for this agent and container")
if not self.agent_online(service_environment.agent_id):
    raise ValueError("agent is offline")
```

Create deployment:

```python
deployment = self.repository.create_deployment(
    project_id=project_id,
    service_id=service_id,
    environment_name=service_environment.environment_name,
    target_agent_id=service_environment.agent_id,
    container_name=service_environment.container_name,
    image_tag=clean_tag,
    resolved_image=resolved_image,
    status="Running",
)
```

In `run_deployment_job()`, resolve the matching service environment and pass it to runner:

```python
service_environment = self.service_environment_repository.get_environment(
    deployment.service_id,
    deployment.environment_name,
)
if service is None or service_environment is None:
    deployment.status = "Failed"
    ...
await self.runner.run(deployment, service, service_environment, self.repository.save_deployment)
```

- [ ] **Step 5: Update DockerDeploymentRunner**

Change signature:

```python
async def run(
    self,
    deployment: Deployment,
    service: DockerService,
    service_environment: ServiceEnvironment,
    record_progress: Callable[[Deployment], None] | None = None,
) -> None:
```

Use `service_environment.networks`, `service_environment.ports`, `service_environment.env`, `service_environment.volumes`, `service_environment.restart_policy`, `service_environment.memory_limit_mb`, and `service_environment.cpu_limit`.

Replace `_container_run_spec()`:

```python
def _container_run_spec(
    self,
    service_environment: ServiceEnvironment,
    resolved_image: str,
) -> dict:
    network_names = [network.docker_name for network in service_environment.networks]
    return {
        "containerName": service_environment.container_name,
        "image": resolved_image,
        "detach": True,
        "restartPolicy": service_environment.restart_policy,
        "ports": [self._parse_port(port) for port in service_environment.ports],
        "env": dict(service_environment.env),
        "volumes": [self._parse_volume(volume) for volume in service_environment.volumes],
        "networks": network_names[:1],
        "resources": {
            "memoryLimitMb": int(service_environment.memory_limit_mb),
            "cpuLimit": float(service_environment.cpu_limit),
        },
    }
```

Keep `_health_check_spec(deployment, service)` unchanged so health checks remain common config.

- [ ] **Step 6: Run deployment tests**

Run:

```bash
conda run -n devops-control-plane pytest tests/test_deployments.py::DeploymentServiceTests::test_deployment_requires_enabled_environment tests/test_deployments.py::DeploymentServiceTests::test_deployment_uses_service_environment_snapshot -q
```

Expected: pass.

- [ ] **Step 7: Commit**

Run:

```bash
git add app/deployments/services.py app/deployments/repositories.py app/deployments/runner.py tests/test_deployments.py
git commit -m "feat: deploy to service environments"
```

---

### Task 6: Runtime Container APIs Resolve Env Query

**Files:**

- Modify: `app/deployments/containers.py`
- Modify: `app/api/routes.py`
- Modify: `tests/test_deployments.py`

- [ ] **Step 1: Write failing runtime resolution tests**

Add:

```python
def test_runtime_service_defaults_to_project_default_environment(self) -> None:
    project, service = self.create_service()
    runtime = self.make_container_runtime_service()

    environment = runtime._require_service_environment(project.id, service.id, None)

    self.assertEqual(environment.environment_name, "dev")
    self.assertEqual(environment.container_name, "billing_dev_billing_api")


def test_runtime_service_rejects_disabled_environment(self) -> None:
    project, service = self.create_service()
    self.environment_service.create_environment(project.id, "prod")

    runtime = self.make_container_runtime_service()

    with self.assertRaisesRegex(ValueError, "service environment is not enabled"):
        runtime._require_service_environment(project.id, service.id, "prod")
```

Add helper:

```python
def make_container_runtime_service(self):
    from app.deployments.containers import ContainerRuntimeService

    return ContainerRuntimeService(
        self.service_repo,
        self.project_repo,
        self.service_environment_repo,
        self.environment_repo,
        self.executor,
        agent_online=lambda agent_id: agent_id == "agent-1",
    )
```

- [ ] **Step 2: Run failing tests**

Run:

```bash
conda run -n devops-control-plane pytest tests/test_deployments.py::DeploymentServiceTests::test_runtime_service_defaults_to_project_default_environment tests/test_deployments.py::DeploymentServiceTests::test_runtime_service_rejects_disabled_environment -q
```

Expected: fail because `ContainerRuntimeService` does not accept environment repositories and has no resolver.

- [ ] **Step 3: Update ContainerRuntimeService constructor**

In `app/deployments/containers.py`:

```python
def __init__(
    self,
    service_repository: ServiceRepository,
    project_repository: ProjectRepository,
    service_environment_repository: ServiceEnvironmentRepository,
    project_environment_repository: ProjectEnvironmentRepository,
    executor: CommandExecutor,
    agent_online: Callable[[str], bool],
    ...
) -> None:
    self.service_environment_repository = service_environment_repository
    self.project_environment_repository = project_environment_repository
```

Add resolver:

```python
def _require_service_environment(
    self,
    project_id: str,
    service_id: str,
    environment_name: Optional[str],
) -> ServiceEnvironment:
    service = self._require_service(project_id, service_id)
    if environment_name:
        clean_environment_name = slugify_name(environment_name)
    else:
        default_environment = self.project_environment_repository.get_default_environment(project_id)
        if default_environment is None:
            raise ValueError("project default environment is required")
        clean_environment_name = default_environment.name
    environment = self.service_environment_repository.get_environment(service.id, clean_environment_name)
    if environment is None or not environment.enabled:
        raise ValueError("service environment is not enabled")
    return environment
```

- [ ] **Step 4: Update runtime methods**

Change public methods:

```python
async def get_status(self, project_id: str, service_id: str, environment_name: Optional[str] = None) -> ContainerRuntimeStatus:
    environment = self._require_service_environment(project_id, service_id, environment_name)
    self._require_agent_online(environment.agent_id)
    container_name = environment.container_name
```

Apply the same pattern to:

- `get_logs(project_id, service_id, environment_name=None)`
- `get_resource_history(project_id, service_id, environment_name=None)`
- `start(project_id, service_id, environment_name=None)`
- `stop(project_id, service_id, environment_name=None)`
- `restart(project_id, service_id, environment_name=None)`
- `delete(project_id, service_id, environment_name=None)`
- `_run_action(project_id, service_id, action, timeout_seconds, environment_name=None, command_action=None)`

Update sampler:

```python
async def sample_all_running_containers(self) -> None:
    for environment in self.service_environment_repository.list_enabled():
        if not environment.agent_id or not environment.container_name:
            continue
        if not self.agent_online(environment.agent_id):
            continue
        sample = await self._sample_running_container_resources(environment.agent_id, environment.container_name)
        if sample is None:
            continue
        await self.history_store.append(environment.agent_id, environment.container_name, sample, now=self.now())
```

- [ ] **Step 5: Update REST routes**

In `app/api/routes.py`, add `env: str | None = None` to container endpoints and pass it:

```python
async def get_container_status_endpoint(
    project_id: str,
    service_id: str,
    env: str | None = None,
) -> ContainerStatusView:
    return _container_status_view(
        await container_runtime_service.get_status(project_id, service_id, env)
    )
```

Apply to logs, resource history, start, stop, restart, and delete.

- [ ] **Step 6: Run tests**

Run:

```bash
conda run -n devops-control-plane pytest tests/test_deployments.py::DeploymentServiceTests::test_runtime_service_defaults_to_project_default_environment tests/test_deployments.py::DeploymentServiceTests::test_runtime_service_rejects_disabled_environment -q
```

Expected: pass.

- [ ] **Step 7: Commit**

Run:

```bash
git add app/deployments/containers.py app/api/routes.py tests/test_deployments.py
git commit -m "feat: resolve runtime container environment"
```

---

### Task 7: REST Schemas And Routes For Environments

**Files:**

- Modify: `app/schemas/rest.py`
- Modify: `app/api/routes.py`
- Modify: `tests/test_deployments.py`

- [ ] **Step 1: Add route-level tests with TestClient**

If no API fixture exists, add focused schema/route tests in `tests/test_deployments.py` using service methods. For route tests, add:

```python
def test_create_deployment_request_requires_environment_name(self) -> None:
    from pydantic import ValidationError
    from app.schemas.rest import CreateDeploymentRequest

    with self.assertRaises(ValidationError):
        CreateDeploymentRequest.model_validate({"image_tag": "v1"})

    request = CreateDeploymentRequest.model_validate({"environment_name": "dev", "image_tag": "v1"})
    self.assertEqual(request.environment_name, "dev")
```

- [ ] **Step 2: Update REST schemas**

In `app/schemas/rest.py`:

```python
class ProjectView(BaseModel):
    id: str
    name: str
    slug: str
    description: str = ""
    created_at: datetime
    updated_at: datetime


class ProjectEnvironmentPayload(BaseModel):
    name: str = Field(..., max_length=80)


class ProjectEnvironmentView(BaseModel):
    id: str
    project_id: str
    name: str
    is_default: bool = False
    created_at: datetime
    updated_at: datetime


class ProjectEnvironmentsResponse(BaseModel):
    items: List[ProjectEnvironmentView] = Field(default_factory=list)
```

Replace network payload:

```python
class ProjectNetworkPayload(BaseModel):
    name: str = Field(..., max_length=100)


class ProjectNetworkView(BaseModel):
    id: str
    project_id: str
    environment_name: str
    name: str
    docker_name: str
    driver: str = "bridge"
    created_at: datetime
    updated_at: datetime
```

Split service schemas:

```python
class ServiceEnvironmentPayload(BaseModel):
    agent_id: str = Field(..., max_length=200)
    container_base_name: str = Field(..., max_length=200)
    ports: List[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    volumes: List[str] = Field(default_factory=list)
    network_ids: List[str] = Field(default_factory=list)
    memory_limit_mb: int = Field(default=0, ge=0)
    cpu_limit: float = Field(default=0, ge=0)
    restart_policy: str = Field(default="unless-stopped", max_length=80)


class ServiceEnvironmentView(ServiceEnvironmentPayload):
    id: str
    project_id: str
    service_id: str
    environment_name: str
    container_name: str
    enabled: bool = True
    networks: List[ProjectNetworkView] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
```

Keep `ServicePayload` for common config only and include `default_environment` for creation:

```python
class ServicePayload(BaseModel):
    name: str = Field(..., max_length=100)
    image_repository_id: str = Field(..., max_length=64)
    build_enabled: bool = False
    build_agent_id: str = Field(default="", max_length=200)
    git_repository: str = Field(default="", max_length=1000)
    default_git_branch: str = Field(default="main", max_length=300)
    dockerfile_path: str = Field(default="Dockerfile", max_length=1000)
    build_context_dir: str = Field(default=".", max_length=1000)
    multi_platform_build_enabled: bool = False
    build_platforms: List[Literal["linux/amd64", "linux/arm64"]] = Field(default_factory=list)
    build_timeout_minutes: int = Field(default=10, ge=1, le=60)
    health_check_port: int = Field(default=0, ge=0)
    health_check_path: str = Field(default="/", max_length=500)
    health_check_timeout_seconds: int = Field(default=5, ge=1)
    health_check_interval_seconds: int = Field(default=2, ge=0)
    health_check_retries: int = Field(default=5, ge=1)
    default_environment: ServiceEnvironmentPayload
```

Add `ServiceUpdatePayload` for common-only updates:

```python
class ServiceUpdatePayload(BaseModel):
    name: str = Field(..., max_length=100)
    image_repository_id: str = Field(..., max_length=64)
    build_enabled: bool = False
    build_agent_id: str = Field(default="", max_length=200)
    git_repository: str = Field(default="", max_length=1000)
    default_git_branch: str = Field(default="main", max_length=300)
    dockerfile_path: str = Field(default="Dockerfile", max_length=1000)
    build_context_dir: str = Field(default=".", max_length=1000)
    multi_platform_build_enabled: bool = False
    build_platforms: List[Literal["linux/amd64", "linux/arm64"]] = Field(default_factory=list)
    build_timeout_minutes: int = Field(default=10, ge=1, le=60)
    health_check_port: int = Field(default=0, ge=0)
    health_check_path: str = Field(default="/", max_length=500)
    health_check_timeout_seconds: int = Field(default=5, ge=1)
    health_check_interval_seconds: int = Field(default=2, ge=0)
    health_check_retries: int = Field(default=5, ge=1)
```

Update `ServiceView`:

```python
class ServiceView(ServiceUpdatePayload):
    id: str
    project_id: str
    image_repository: str = ""
    default_environment_name: str = "dev"
    project_environments: List[ProjectEnvironmentView] = Field(default_factory=list)
    environments: List[ServiceEnvironmentView] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
```

Update deployment schemas:

```python
class CreateDeploymentRequest(BaseModel):
    environment_name: str = Field(..., max_length=80)
    image_tag: str = Field(..., max_length=200)


class DeploymentView(BaseModel):
    id: str
    project_id: str
    service_id: str
    environment_name: str
    target_agent_id: str
    container_name: str
    image_tag: str
    resolved_image: str
    status: str
    ...
```

- [ ] **Step 3: Update route view mappers**

Add:

```python
def _project_environment_view(environment) -> ProjectEnvironmentView:
    return ProjectEnvironmentView(
        id=environment.id,
        project_id=environment.project_id,
        name=environment.name,
        is_default=environment.is_default,
        created_at=environment.created_at,
        updated_at=environment.updated_at,
    )


def _service_environment_view(environment) -> ServiceEnvironmentView:
    return ServiceEnvironmentView(
        id=environment.id,
        project_id=environment.project_id,
        service_id=environment.service_id,
        environment_name=environment.environment_name,
        agent_id=environment.agent_id,
        container_base_name=environment.container_base_name,
        container_name=environment.container_name,
        ports=environment.ports,
        env=environment.env,
        volumes=environment.volumes,
        network_ids=environment.network_ids,
        networks=[_project_network_view(network) for network in environment.networks],
        memory_limit_mb=environment.memory_limit_mb,
        cpu_limit=environment.cpu_limit,
        restart_policy=environment.restart_policy,
        enabled=environment.enabled,
        created_at=environment.created_at,
        updated_at=environment.updated_at,
    )
```

Update `_service_view()` to include project environments and service environments.

- [ ] **Step 4: Add environment routes**

In `app/api/routes.py`:

```python
@router.get("/projects/{project_id}/environments", response_model=ProjectEnvironmentsResponse)
async def list_project_environments_endpoint(project_id: str) -> ProjectEnvironmentsResponse:
    try:
        return ProjectEnvironmentsResponse(
            items=[_project_environment_view(item) for item in project_environment_service.list_environments(project_id)]
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post("/projects/{project_id}/environments", response_model=ProjectEnvironmentView)
async def create_project_environment_endpoint(project_id: str, body: ProjectEnvironmentPayload) -> ProjectEnvironmentView:
    try:
        return _project_environment_view(project_environment_service.create_environment(project_id, body.name))
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post("/projects/{project_id}/environments/{name}/set-default", response_model=ProjectEnvironmentView)
async def set_default_project_environment_endpoint(project_id: str, name: str) -> ProjectEnvironmentView:
    try:
        return _project_environment_view(project_environment_service.set_default_environment(project_id, name))
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.delete("/projects/{project_id}/environments/{name}")
async def delete_project_environment_endpoint(project_id: str, name: str) -> dict:
    try:
        if not project_environment_service.delete_environment(project_id, name):
            raise HTTPException(status_code=404, detail="project environment not found")
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return {"ok": True}
```

- [ ] **Step 5: Update service environment routes**

Add:

```python
@router.post("/projects/{project_id}/services/{service_id}/environments/{name}/enable", response_model=ServiceEnvironmentView)
async def enable_service_environment_endpoint(project_id: str, service_id: str, name: str) -> ServiceEnvironmentView:
    try:
        return _service_environment_view(service_service.enable_environment(project_id, service_id, name))
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.put("/projects/{project_id}/services/{service_id}/environments/{name}", response_model=ServiceEnvironmentView)
async def update_service_environment_endpoint(project_id: str, service_id: str, name: str, body: ServiceEnvironmentPayload) -> ServiceEnvironmentView:
    try:
        return _service_environment_view(
            service_service.update_environment(project_id, service_id, name, **body.model_dump())
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.delete("/projects/{project_id}/services/{service_id}/environments/{name}")
async def delete_service_environment_endpoint(project_id: str, service_id: str, name: str) -> dict:
    try:
        if not service_service.delete_environment(project_id, service_id, name):
            raise HTTPException(status_code=404, detail="service environment not found")
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return {"ok": True}
```

- [ ] **Step 6: Update deployment endpoints**

Use `body.environment_name` on create:

```python
deployment = deployment_service.start_deployment(
    project_id,
    service_id,
    body.environment_name,
    body.image_tag,
)
```

Filter list:

```python
async def list_deployments_endpoint(
    project_id: str,
    service_id: str,
    env: str | None = None,
) -> DeploymentsResponse:
    return DeploymentsResponse(
        items=[
            _deployment_view(item)
            for item in deployment_service.list_deployments(project_id, service_id, env)
        ]
    )
```

- [ ] **Step 7: Run schema and backend tests**

Run:

```bash
conda run -n devops-control-plane pytest tests/test_deployments.py -q
```

Expected: deployment tests pass after updating old helper payloads to the new common/environment shape.

- [ ] **Step 8: Commit**

Run:

```bash
git add app/schemas/rest.py app/api/routes.py tests/test_deployments.py
git commit -m "feat: expose environment APIs"
```

---

### Task 8: Update Backend Wiring And Storage Tests

**Files:**

- Modify: `app/deployments/wiring.py`
- Modify: `app/deployments/__init__.py`
- Modify: `tests/test_postgres_storage.py`
- Modify: `tests/test_service_build_prechecks.py` if buildable service helpers use removed runtime fields.
- Modify: `tests/test_image_registries.py` if service creation helpers use removed runtime fields.

- [ ] **Step 1: Run broader backend tests to expose stale constructors**

Run:

```bash
conda run -n devops-control-plane pytest tests/test_postgres_storage.py tests/test_service_build_prechecks.py tests/test_image_registries.py -q
```

Expected: failures for changed repository constructors, `Project.slug`, and service creation payload names.

- [ ] **Step 2: Update wiring constructors**

Ensure `app/deployments/wiring.py` passes repositories in this order:

```python
project_repository = PostgresProjectRepository(SessionLocal)
project_environment_repository = PostgresProjectEnvironmentRepository(SessionLocal)
project_network_repository = PostgresProjectNetworkRepository(SessionLocal)
service_repository = PostgresServiceRepository(SessionLocal)
service_environment_repository = PostgresServiceEnvironmentRepository(SessionLocal)

project_service = ProjectService(project_repository, project_environment_repository)
project_network_service = ProjectNetworkService(
    project_network_repository,
    project_repository,
    project_environment_repository,
)
project_environment_service = ProjectEnvironmentService(
    project_environment_repository,
    project_repository,
    on_environment_created=project_network_service.ensure_environment_networks,
)
service_service = ServiceService(
    service_repository,
    project_repository,
    project_environment_repository,
    service_environment_repository,
    agent_exists=agent_registry.has_agent,
    image_registry_service=image_registry_service,
    network_repository=project_network_repository,
)
container_runtime_service = ContainerRuntimeService(
    service_repository,
    project_repository,
    service_environment_repository,
    project_environment_repository,
    command_executor,
    agent_online=agent_registry.is_online,
)
deployment_service = DeploymentService(
    deployment_repository,
    service_repository,
    service_environment_repository,
    project_repository,
    runner,
    agent_online=agent_registry.is_online,
    image_registry_service=image_registry_service,
)
```

- [ ] **Step 3: Update affected tests**

In each failing test helper, replace:

```python
default_agent_id="agent-1",
container_name="billing-api",
```

with:

```python
agent_id="agent-1",
container_base_name="billing-api",
```

Keep build fields on the common service payload unchanged.

- [ ] **Step 4: Run targeted tests**

Run:

```bash
conda run -n devops-control-plane pytest tests/test_postgres_storage.py tests/test_service_build_prechecks.py tests/test_image_registries.py -q
```

Expected: pass.

- [ ] **Step 5: Commit**

Run:

```bash
git add app/deployments/wiring.py app/deployments/__init__.py tests/test_postgres_storage.py tests/test_service_build_prechecks.py tests/test_image_registries.py
git commit -m "test: update storage tests for environments"
```

---

### Task 9: Frontend Entity Types And API Clients

**Files:**

- Modify: `frontend/src/entities/project/model/types.ts`
- Modify: `frontend/src/entities/project/api/projectApi.ts`
- Modify: `frontend/src/entities/project-network/model/types.ts`
- Modify: `frontend/src/entities/project-network/api/projectNetworkApi.ts`
- Modify: `frontend/src/entities/service/model/types.ts`
- Modify: `frontend/src/entities/service/api/serviceApi.ts`
- Modify: `frontend/src/entities/deployment/model/types.ts`
- Modify: `frontend/src/entities/deployment/api/deploymentApi.ts`

- [ ] **Step 1: Update TypeScript project and environment types**

In `frontend/src/entities/project/model/types.ts`:

```ts
export interface Project {
  id: string
  name: string
  slug: string
  description: string
  created_at: string
  updated_at: string
}

export interface ProjectEnvironment {
  id: string
  project_id: string
  name: string
  is_default: boolean
  created_at: string
  updated_at: string
}

export interface ProjectEnvironmentPayload {
  name: string
}
```

In `projectApi.ts`, add:

```ts
export async function fetchProjectEnvironments(projectId: string): Promise<ProjectEnvironment[]> {
  const { data } = await http.get<ItemsResponse<ProjectEnvironment>>(
    `/api/projects/${encodeURIComponent(projectId)}/environments`,
  )
  return data?.items ?? []
}

export async function createProjectEnvironment(
  projectId: string,
  payload: ProjectEnvironmentPayload,
): Promise<ProjectEnvironment> {
  const { data } = await http.post<ProjectEnvironment>(
    `/api/projects/${encodeURIComponent(projectId)}/environments`,
    payload,
  )
  return data
}

export async function setDefaultProjectEnvironment(projectId: string, name: string): Promise<ProjectEnvironment> {
  const { data } = await http.post<ProjectEnvironment>(
    `/api/projects/${encodeURIComponent(projectId)}/environments/${encodeURIComponent(name)}/set-default`,
  )
  return data
}

export async function deleteProjectEnvironment(projectId: string, name: string): Promise<void> {
  await http.delete(`/api/projects/${encodeURIComponent(projectId)}/environments/${encodeURIComponent(name)}`)
}
```

- [ ] **Step 2: Update service types**

In `frontend/src/entities/service/model/types.ts`, replace current service runtime fields:

```ts
export interface ServiceEnvironmentPayload {
  agent_id: string
  container_base_name: string
  ports: string[]
  env: Record<string, string>
  volumes: string[]
  network_ids: string[]
  memory_limit_mb: number
  cpu_limit: number
  restart_policy: string
}

export interface ServiceEnvironment extends ServiceEnvironmentPayload {
  id: string
  project_id: string
  service_id: string
  environment_name: string
  container_name: string
  enabled: boolean
  networks: ProjectNetwork[]
  created_at: string
  updated_at: string
}

export interface DockerService {
  id: string
  project_id: string
  name: string
  image_repository_id: string
  image_repository: string
  build_enabled: boolean
  build_agent_id: string
  git_repository: string
  default_git_branch: string
  dockerfile_path: string
  build_context_dir: string
  multi_platform_build_enabled: boolean
  build_platforms: BuildPlatform[]
  build_timeout_minutes: number
  health_check_port: number
  health_check_path: string
  health_check_timeout_seconds: number
  health_check_interval_seconds: number
  health_check_retries: number
  default_environment_name: string
  project_environments: ProjectEnvironment[]
  environments: ServiceEnvironment[]
  created_at: string
  updated_at: string
}

export interface ServicePayload {
  name: string
  image_repository_id: string
  build_enabled: boolean
  build_agent_id: string
  git_repository: string
  default_git_branch: string
  dockerfile_path: string
  build_context_dir: string
  multi_platform_build_enabled: boolean
  build_platforms: BuildPlatform[]
  build_timeout_minutes: number
  health_check_port: number
  health_check_path: string
  health_check_timeout_seconds: number
  health_check_interval_seconds: number
  health_check_retries: number
  default_environment: ServiceEnvironmentPayload
}
```

Import `ProjectEnvironment` from `@/entities/project`.

- [ ] **Step 3: Update service API client**

Add environment-aware query helper:

```ts
function envParams(environmentName?: string) {
  return environmentName ? { params: { env: environmentName } } : undefined
}
```

Update runtime calls:

```ts
export async function fetchContainerStatus(
  projectId: string,
  serviceId: string,
  environmentName?: string,
): Promise<ContainerStatus> {
  const { data } = await http.get<ContainerStatus>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/container`,
    envParams(environmentName),
  )
  return data
}
```

Apply the same optional `environmentName` argument to logs, resource history, start, stop, restart, and delete.

Add service environment APIs:

```ts
export async function enableServiceEnvironment(
  projectId: string,
  serviceId: string,
  environmentName: string,
): Promise<ServiceEnvironment> {
  const { data } = await http.post<ServiceEnvironment>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/environments/${encodeURIComponent(environmentName)}/enable`,
  )
  return data
}

export async function updateServiceEnvironment(
  projectId: string,
  serviceId: string,
  environmentName: string,
  payload: ServiceEnvironmentPayload,
): Promise<ServiceEnvironment> {
  const { data } = await http.put<ServiceEnvironment>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/environments/${encodeURIComponent(environmentName)}`,
    payload,
  )
  return data
}

export async function deleteServiceEnvironment(
  projectId: string,
  serviceId: string,
  environmentName: string,
): Promise<void> {
  await http.delete(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/environments/${encodeURIComponent(environmentName)}`,
  )
}
```

- [ ] **Step 4: Update deployment API**

In `frontend/src/entities/deployment/model/types.ts`, add:

```ts
environment_name: string
```

In API:

```ts
export async function createDeployment(
  projectId: string,
  serviceId: string,
  environmentName: string,
  imageTag: string,
): Promise<CreatedTask> {
  const { data } = await http.post<CreatedTask>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/deployments`,
    { environment_name: environmentName, image_tag: imageTag },
  )
  return data
}

export async function fetchDeployments(
  projectId: string,
  serviceId: string,
  environmentName?: string,
): Promise<Deployment[]> {
  const { data } = await http.get<ItemsResponse<Deployment>>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/deployments`,
    environmentName ? { params: { env: environmentName } } : undefined,
  )
  return data?.items ?? []
}
```

- [ ] **Step 5: Run typecheck to expose frontend call sites**

Run:

```bash
cd frontend && npm run build
```

Expected: build fails because service create/detail/config code still references removed fields. Those call sites are addressed in Tasks 10-12.

- [ ] **Step 6: Commit after Task 12 passes frontend build**

Do not commit this task alone if TypeScript is broken. Commit with Tasks 10-12 after `npm run build` passes.

---

### Task 10: Frontend Service Create Flow

**Files:**

- Modify: `frontend/src/features/services/create/model/serviceCreateWizard.ts`
- Modify: `frontend/src/features/services/create/model/serviceCreateWizard.test.ts`
- Modify: `frontend/src/features/services/create/ui/ServiceBasicStep.vue`
- Modify: `frontend/src/features/services/create/ui/ServiceRuntimeStep.vue`
- Modify: `frontend/src/features/services/create/ui/ServiceReviewStep.vue`
- Modify: `frontend/src/features/services/create/ui/ServiceCreatePreview.vue`

- [ ] **Step 1: Update wizard test expectations**

In `serviceCreateWizard.test.ts`, update expected payload shape:

```ts
expect(payload).toMatchObject({
  name: 'api',
  image_repository_id: 'repo-1',
  default_environment: {
    agent_id: 'agent-1',
    container_base_name: 'api',
    ports: ['8080:80'],
    env: { APP_ENV: 'dev' },
    volumes: [],
    network_ids: [],
    memory_limit_mb: 0,
    cpu_limit: 0,
    restart_policy: 'unless-stopped',
  },
})
```

- [ ] **Step 2: Update wizard model**

Use common fields at top level and runtime fields under `defaultEnvironment`:

```ts
export interface ServiceCreateForm {
  name: string
  imageRepositoryId: string
  buildEnabled: boolean
  buildAgentId: string
  gitRepository: string
  defaultGitBranch: string
  dockerfilePath: string
  buildContextDir: string
  multiPlatformBuildEnabled: boolean
  buildPlatforms: BuildPlatform[]
  buildTimeoutMinutes: number
  healthCheckPort: number
  healthCheckPath: string
  healthCheckTimeoutSeconds: number
  healthCheckIntervalSeconds: number
  healthCheckRetries: number
  defaultEnvironment: {
    agentId: string
    containerBaseName: string
    ports: PortRow[]
    env: EnvRow[]
    volumes: VolumeRow[]
    networkIds: string[]
    memoryLimitMb: number
    cpuLimit: number
    restartPolicy: string
  }
}
```

Map to payload:

```ts
export function serviceCreateFormToPayload(form: ServiceCreateForm): ServicePayload {
  return {
    name: form.name.trim(),
    image_repository_id: form.imageRepositoryId,
    build_enabled: form.buildEnabled,
    build_agent_id: form.buildAgentId,
    git_repository: form.gitRepository.trim(),
    default_git_branch: form.defaultGitBranch.trim() || 'main',
    dockerfile_path: form.dockerfilePath.trim() || 'Dockerfile',
    build_context_dir: form.buildContextDir.trim() || '.',
    multi_platform_build_enabled: form.multiPlatformBuildEnabled,
    build_platforms: form.multiPlatformBuildEnabled ? form.buildPlatforms : [],
    build_timeout_minutes: form.buildTimeoutMinutes,
    health_check_port: form.healthCheckPort,
    health_check_path: form.healthCheckPath || '/',
    health_check_timeout_seconds: form.healthCheckTimeoutSeconds,
    health_check_interval_seconds: form.healthCheckIntervalSeconds,
    health_check_retries: form.healthCheckRetries,
    default_environment: {
      agent_id: form.defaultEnvironment.agentId,
      container_base_name: form.defaultEnvironment.containerBaseName.trim() || form.name.trim(),
      ports: form.defaultEnvironment.ports.map(formatPortRow).filter(Boolean),
      env: envRowsToRecord(form.defaultEnvironment.env),
      volumes: form.defaultEnvironment.volumes.map(formatVolumeRow).filter(Boolean),
      network_ids: form.defaultEnvironment.networkIds,
      memory_limit_mb: form.defaultEnvironment.memoryLimitMb,
      cpu_limit: form.defaultEnvironment.cpuLimit,
      restart_policy: form.defaultEnvironment.restartPolicy || 'unless-stopped',
    },
  }
}
```

- [ ] **Step 3: Update UI labels**

In runtime step, rename container field to “基础容器名” and bind to `form.defaultEnvironment.containerBaseName`.

Show preview text:

```vue
<ElText type="info">
  真实容器名将在后端按 项目_环境_基础容器名 生成
</ElText>
```

- [ ] **Step 4: Run wizard tests**

Run:

```bash
cd frontend && npm test -- serviceCreateWizard.test.ts
```

Expected: pass.

- [ ] **Step 5: Commit after frontend build passes in Task 12**

Do not commit while `npm run build` is failing.

---

### Task 11: Frontend Service Detail State And Tabs

**Files:**

- Modify: `frontend/src/pages/service-detail/ui/ServiceDetailPage.vue`
- Modify: `frontend/src/pages/service-detail/ui/ServiceDetailPage.test.ts`
- Modify: `frontend/src/widgets/service-detail/ui/tabs/OverviewTab.vue`
- Modify: `frontend/src/widgets/service-detail/ui/tabs/DeployTab.vue`
- Modify: `frontend/src/widgets/service-detail/ui/tabs/BuildsTab.vue`
- Create: `frontend/src/widgets/service-detail/ui/tabs/RuntimeTab.vue`
- Delete or stop using: `frontend/src/widgets/service-detail/ui/tabs/LogsTab.vue`
- Delete or stop using: `frontend/src/widgets/service-detail/ui/tabs/MonitorTab.vue`

- [ ] **Step 1: Update source-contract tests**

In `ServiceDetailPage.test.ts`, replace old logs/monitor expectations:

```ts
describe('ServiceDetailPage environment tabs contract', () => {
  it('keeps runtime and config tabs environment-aware through the env query', () => {
    expect(componentSource).toContain("const environmentTabs = ['runtime', 'config']")
    expect(componentSource).toContain('selectedEnvironmentName')
    expect(componentSource).toContain("query: { ...route.query, env: value }")
  })

  it('uses the new five-tab service layout', () => {
    expect(componentSource).toContain('<ElTabPane label="概览" name="overview">')
    expect(componentSource).toContain('<ElTabPane label="发布" name="deploy">')
    expect(componentSource).toContain('<ElTabPane label="构建" name="builds">')
    expect(componentSource).toContain('<ElTabPane label="运行情况" name="runtime">')
    expect(componentSource).toContain('<ElTabPane label="配置" name="config">')
    expect(componentSource).not.toContain('name="logs"')
    expect(componentSource).not.toContain('name="monitor"')
  })
})
```

- [ ] **Step 2: Update active tab list and selected environment**

In `ServiceDetailPage.vue`:

```ts
const validTabs = ['overview', 'deploy', 'builds', 'runtime', 'config']
const environmentTabs = ['runtime', 'config']

const selectedEnvironmentName = computed({
  get: () => {
    const queryEnv = route.query.env as string | undefined
    const enabledNames = service.value?.environments.filter((item) => item.enabled).map((item) => item.environment_name) ?? []
    if (queryEnv && enabledNames.includes(queryEnv)) return queryEnv
    return service.value?.default_environment_name ?? 'dev'
  },
  set: (value: string) => {
    router.replace({ query: { ...route.query, env: value } })
  },
})

watch(activeTab, (tab) => {
  if (!environmentTabs.includes(tab)) {
    const nextQuery = { ...route.query }
    delete nextQuery.env
    router.replace({ query: nextQuery })
  }
})
```

- [ ] **Step 3: Use selected environment in runtime loaders**

Update runtime calls:

```ts
containerStatus.value = await fetchContainerStatus(props.projectId, props.serviceId, selectedEnvironmentName.value)
containerResourceHistory.value = await fetchContainerResourceHistory(props.projectId, props.serviceId, selectedEnvironmentName.value)
containerLogs.value = await fetchContainerLogs(props.projectId, props.serviceId, selectedEnvironmentName.value)
```

Update actions:

```ts
await stopServiceContainer(props.projectId, props.serviceId, selectedEnvironmentName.value)
await restartServiceContainer(props.projectId, props.serviceId, selectedEnvironmentName.value)
```

- [ ] **Step 4: Update deployment dialog**

Add:

```ts
const deployEnvironmentName = ref('')

watch(service, (next) => {
  deployEnvironmentName.value = next?.default_environment_name ?? ''
})
```

Update submit:

```ts
const environmentName = deployEnvironmentName.value.trim()
if (!environmentName) {
  ElMessage.warning('请选择发布环境')
  return
}
const deployment = await createDeployment(props.projectId, props.serviceId, environmentName, tag)
```

- [ ] **Step 5: Create RuntimeTab**

`RuntimeTab.vue` should accept the existing logs/resource/container props previously split between logs and monitor tabs:

```vue
<script setup lang="ts">
import type { ContainerLogs, ContainerResourceHistory, ContainerStatus } from '@/entities/service'
import ServiceLogs from '@/widgets/service-detail/ui/ServiceLogs.vue'

defineProps<{
  environmentName: string
  containerStatus: ContainerStatus | null
  containerLogs: ContainerLogs | null
  containerResourceHistory: ContainerResourceHistory | null
  containerLoading: boolean
  logsLoading: boolean
  resourceHistoryLoading: boolean
}>()
</script>

<template>
  <div class="runtime-tab">
    <section class="runtime-detail-panel">
      <h3>{{ environmentName }}</h3>
      <p>{{ containerStatus?.status || 'Unknown' }}</p>
      <p>{{ containerStatus?.image || '-' }}</p>
    </section>
    <ServiceLogs :logs="containerLogs?.logs || ''" :loading="logsLoading" :fill="true" />
  </div>
</template>
```

Use the existing resource monitor markup from `MonitorTab.vue` when moving content; keep CSS classes stable where possible.

- [ ] **Step 6: Run tests**

Run:

```bash
cd frontend && npm test -- ServiceDetailPage.test.ts
```

Expected: source-contract tests pass.

- [ ] **Step 7: Commit after frontend build passes in Task 12**

Do not commit while `npm run build` is failing.

---

### Task 12: Frontend Config And Project Environment Management

**Files:**

- Modify: `frontend/src/features/services/config/model/serviceConfigForm.ts`
- Modify: `frontend/src/widgets/service-detail/ui/tabs/ConfigTab.vue`
- Modify: `frontend/src/features/services/config/ui/*.vue`
- Modify: `frontend/src/pages/project-detail/ui/ProjectDetailPage.vue`
- Modify: `frontend/src/entities/project-network/api/projectNetworkApi.ts`

- [ ] **Step 1: Split config forms**

In `serviceConfigForm.ts`, create common and environment forms:

```ts
export interface ServiceCommonConfigForm {
  name: string
  imageRepositoryId: string
  buildEnabled: boolean
  buildAgentId: string
  gitRepository: string
  defaultGitBranch: string
  dockerfilePath: string
  buildContextDir: string
  multiPlatformBuildEnabled: boolean
  buildPlatforms: BuildPlatform[]
  buildTimeoutMinutes: number
  healthCheckPort: number
  healthCheckPath: string
  healthCheckTimeoutSeconds: number
  healthCheckIntervalSeconds: number
  healthCheckRetries: number
}

export interface ServiceEnvironmentConfigForm {
  agentId: string
  containerBaseName: string
  ports: PortRow[]
  env: EnvRow[]
  volumes: VolumeRow[]
  networkIds: string[]
  memoryLimitMb: number
  cpuLimit: number
  restartPolicy: string
}
```

Add mappers:

```ts
export function serviceEnvironmentFormToPayload(form: ServiceEnvironmentConfigForm): ServiceEnvironmentPayload {
  return {
    agent_id: form.agentId,
    container_base_name: form.containerBaseName.trim(),
    ports: form.ports.map(formatPortRow).filter(Boolean),
    env: envRowsToRecord(form.env),
    volumes: form.volumes.map(formatVolumeRow).filter(Boolean),
    network_ids: form.networkIds,
    memory_limit_mb: form.memoryLimitMb,
    cpu_limit: form.cpuLimit,
    restart_policy: form.restartPolicy || 'unless-stopped',
  }
}
```

- [ ] **Step 2: Update ConfigTab props and layout**

`ConfigTab.vue` should receive:

```ts
defineProps<{
  service: DockerService | null
  selectedEnvironment: ServiceEnvironment | null
  selectedEnvironmentName: string
  agents: AgentInfo[]
  networks: ProjectNetwork[]
  editingSection: string
  saving: boolean
  commonForm: ServiceCommonConfigForm
  environmentForm: ServiceEnvironmentConfigForm
}>()
```

Template split:

```vue
<BasicInfoSection ... />
<BuildSection ... />
<HealthCheckSection ... />
<RuntimeSection :environment="selectedEnvironment" ... />
<NetworkSection :environment="selectedEnvironment" ... />
<ContainerDataSection :environment="selectedEnvironment" ... />
```

- [ ] **Step 3: Project environment management UI**

In `ProjectDetailPage.vue`, load project environments:

```ts
const environments = ref<ProjectEnvironment[]>([])

async function loadEnvironments() {
  environments.value = await fetchProjectEnvironments(props.projectId)
}
```

Add actions:

```ts
async function submitEnvironmentCreate() {
  await createProjectEnvironment(props.projectId, { name: environmentName.value })
  environmentName.value = ''
  await loadEnvironments()
}

async function setDefaultEnvironment(name: string) {
  await setDefaultProjectEnvironment(props.projectId, name)
  await loadEnvironments()
}

async function removeEnvironment(name: string) {
  await deleteProjectEnvironment(props.projectId, name)
  await loadEnvironments()
}
```

Template:

```vue
<section class="project-environments">
  <header>
    <h2>环境</h2>
    <ElInput v-model="environmentName" placeholder="dev" />
    <ElButton @click="submitEnvironmentCreate">新增环境</ElButton>
  </header>
  <ElTable :data="environments">
    <ElTableColumn prop="name" label="环境" />
    <ElTableColumn label="默认">
      <template #default="{ row }">
        <ElTag v-if="row.is_default">默认</ElTag>
      </template>
    </ElTableColumn>
    <ElTableColumn label="操作">
      <template #default="{ row }">
        <ElButton v-if="!row.is_default" @click="setDefaultEnvironment(row.name)">设为默认</ElButton>
        <ElButton v-if="!row.is_default" type="danger" @click="removeEnvironment(row.name)">删除</ElButton>
      </template>
    </ElTableColumn>
  </ElTable>
</section>
```

- [ ] **Step 4: Update network API and UI**

`ProjectNetworkPayload` should only contain:

```ts
export interface ProjectNetworkPayload {
  name: string
}
```

Network creation should expect multiple generated rows:

```ts
export async function createProjectNetwork(
  projectId: string,
  payload: ProjectNetworkPayload,
): Promise<ProjectNetwork[]> {
  const { data } = await http.post<ItemsResponse<ProjectNetwork>>(
    `/api/projects/${encodeURIComponent(projectId)}/networks`,
    payload,
  )
  return data?.items ?? []
}
```

Update project network UI to remove Docker name input and display generated `docker_name` by environment.

- [ ] **Step 5: Run frontend build and tests**

Run:

```bash
cd frontend && npm run build
cd frontend && npm test
```

Expected: both pass.

- [ ] **Step 6: Commit frontend changes**

Run:

```bash
git add frontend/src/entities frontend/src/features/services frontend/src/pages/service-detail frontend/src/widgets/service-detail frontend/src/pages/project-detail
git commit -m "feat: add frontend environment management"
```

---

### Task 13: Full Verification And Documentation Sync

**Files:**

- Modify only if verification exposes a missing design note: `docs/superpowers/specs/2026-06-29-service-project-multi-environment-design.md`
- Modify only if implementation notes are useful: `docs/design/runtime-operation-protocol.md`

- [ ] **Step 1: Run backend full test suite**

Run:

```bash
conda run -n devops-control-plane pytest -q
```

Expected: all tests pass.

- [ ] **Step 2: Run frontend full verification**

Run:

```bash
cd frontend && npm run build
cd frontend && npm test
```

Expected: build and tests pass.

- [ ] **Step 3: Inspect git status**

Run:

```bash
git status --short
```

Expected: only intentionally modified implementation files remain, or clean working tree after commits. Existing unrelated user files such as `.superpowers/`, `build-image.sh`, or previously untracked docs should remain untouched unless the user asks to handle them.

- [ ] **Step 4: Commit final fixes if any**

If verification required edits, commit them:

```bash
git add app/deployments/services.py app/api/routes.py frontend/src/pages/service-detail/ui/ServiceDetailPage.vue
git commit -m "fix: stabilize multi environment workflow"
```

Replace the concrete file list above with the actual files changed by the verification fix. Use a concrete file list instead of `git add .` because the repository may contain unrelated user changes.
