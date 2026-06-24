# Image Registry Page Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move registry credentials to namespaces and replace the current combined image-registry view with a hierarchical catalog and a repository detail page.

**Architecture:** Registry, namespace, and repository become explicit persistence boundaries. The backend exposes a nested catalog read model plus a repository detail read model, while tag synchronization resolves credentials through the repository's namespace. The Vue frontend uses focused catalog/detail views and a pure tag-row helper for merged multi-platform cells.

**Tech Stack:** Python 3.11, FastAPI, SQLAlchemy Core, unittest, Vue 3, TypeScript, Vue Router, Element Plus, Vite.

---

## File Structure

- `app/db/schema.py`: store credentials on namespaces and make repositories belong only to namespaces.
- `app/image_registries/domain.py`: define registry, namespace, repository, catalog, detail, and conflict domain objects.
- `app/image_registries/repositories.py`: persist the new model and build catalog/detail queries.
- `app/image_registries/services.py`: enforce create/update/delete rules and coordinate namespace authentication.
- `app/image_registries/clients.py`: authenticate with `ImageNamespace` credentials.
- `app/image_registries/__init__.py`: export the revised public domain API.
- `app/schemas/rest.py`: define namespace, catalog, repository-detail, and conflict response contracts.
- `app/api/routes.py`: expose the redesigned API and remove registry deletion.
- `tests/test_image_registries.py`: cover persistence, domain rules, client authentication, and API serialization.
- `tests/test_deployments.py`: verify service-backed deletion protection and existing deployment path resolution.
- `frontend/src/api/imageRegistries.ts`: expose the new frontend API contracts.
- `frontend/src/features/image-registries/model/tagRows.ts`: flatten tags and calculate merged Tag row spans.
- `frontend/src/views/ImageRegistryList.vue`: render and manage the hierarchical catalog.
- `frontend/src/views/ImageRepositoryDetail.vue`: render associated services and merged tag rows.
- `frontend/src/router/index.ts`: register the repository detail route.

### Task 1: Move Credentials to Namespaces

**Files:**
- Modify: `app/db/schema.py`
- Modify: `app/image_registries/domain.py`
- Modify: `app/image_registries/repositories.py`
- Modify: `tests/test_image_registries.py`

- [ ] **Step 1: Write failing persistence tests**

Replace the old registry credential/repository-creates-namespace tests with:

```python
def test_persists_namespace_credentials_and_repository_uses_namespace(self) -> None:
    registry = self.repository.save_registry(
        ImageRegistry(
            id="registry-1",
            name="Aliyun",
            registry_type="aliyun_acr",
            registry_url="crpi.example.com",
        )
    )
    namespace = self.repository.save_namespace(
        ImageNamespace(
            id="namespace-1",
            registry_id=registry.id,
            name="billing",
            username="billing-user",
            password="secret",
        )
    )

    image_repository = self.repository.save_repository(
        namespace.id,
        "api",
    )
    reloaded_namespace = self.repository.get_namespace(namespace.id)

    self.assertEqual(reloaded_namespace.username, "billing-user")
    self.assertEqual(reloaded_namespace.password, "secret")
    self.assertEqual(image_repository.namespace_id, namespace.id)
    self.assertEqual(image_repository.registry_id, registry.id)
    self.assertEqual(image_repository.full_name, "crpi.example.com/billing/api")


def test_repository_requires_existing_namespace(self) -> None:
    with self.assertRaisesRegex(KeyError, "image namespace not found"):
        self.repository.save_repository("missing", "api")


def test_rejects_duplicate_namespace_and_repository_names(self) -> None:
    registry = self.repository.save_registry(
        ImageRegistry(
            id="registry-1",
            name="Aliyun",
            registry_type="aliyun_acr",
            registry_url="crpi.example.com",
        )
    )
    namespace = self.repository.save_namespace(
        ImageNamespace(
            id="namespace-1",
            registry_id=registry.id,
            name="billing",
        )
    )
    self.repository.save_repository(namespace.id, "api")

    with self.assertRaisesRegex(ValueError, "image namespace already exists"):
        self.repository.save_namespace(
            ImageNamespace(
                id="namespace-2",
                registry_id=registry.id,
                name="billing",
            )
        )
    with self.assertRaisesRegex(ValueError, "image repository already exists"):
        self.repository.save_repository(namespace.id, "api")
```

- [ ] **Step 2: Run the tests and verify RED**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_image_registries.ImageRegistryRepositoryTests.test_persists_namespace_credentials_and_repository_uses_namespace \
  tests.test_image_registries.ImageRegistryRepositoryTests.test_repository_requires_existing_namespace -v
```

Expected: failures because `ImageNamespace` has no credential fields and
`save_namespace`/the new `save_repository(namespace_id, name)` API do not exist.

- [ ] **Step 3: Change the schema and domain objects**

Use these table shapes:

```python
image_registries = Table(
    "image_registries",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("name", String(100), nullable=False),
    Column("registry_type", String(80), nullable=False),
    Column("registry_url", String(500), nullable=False, unique=True),
    Column("auth_config", JSON, nullable=False, default=dict),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

image_namespaces = Table(
    "image_namespaces",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("registry_id", String(64), ForeignKey("image_registries.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("name", String(200), nullable=False),
    Column("username", String(300), nullable=False, default=""),
    Column("password", String(1000), nullable=False, default=""),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("registry_id", "name"),
)

image_repositories = Table(
    "image_repositories",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("namespace_id", String(64), ForeignKey("image_namespaces.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("name", String(300), nullable=False),
    Column("last_synced_at", DateTime(timezone=True), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("namespace_id", "name"),
)
```

Update the domain objects:

```python
@dataclass
class ImageRegistry:
    id: str
    name: str
    registry_type: str
    registry_url: str
    auth_config: dict[str, str] = field(default_factory=dict)
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)


@dataclass
class ImageNamespace:
    id: str
    registry_id: str
    name: str
    username: str = ""
    password: str = ""
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
```

Keep derived `registry_id`, `namespace`, and `registry_url` fields on
`ImageRepository` because deployment consumers already use that read model.

- [ ] **Step 4: Implement namespace persistence and revised repository joins**

Add protocol methods:

```python
def get_namespace(self, namespace_id: str) -> Optional[ImageNamespace]: ...
def save_namespace(self, namespace: ImageNamespace) -> ImageNamespace: ...
def delete_namespace(self, namespace_id: str) -> bool: ...
def save_repository(
    self,
    namespace_id: str,
    name: str,
    repository_id: str | None = None,
) -> ImageRepository: ...
```

Make `_repository_select()` join repositories to namespaces and registries:

```python
return (
    select(
        image_repositories.c.id,
        image_namespaces.c.registry_id,
        image_repositories.c.namespace_id,
        image_namespaces.c.name.label("namespace"),
        image_repositories.c.name,
        image_registries.c.registry_url,
        image_repositories.c.last_synced_at,
        image_repositories.c.created_at,
        image_repositories.c.updated_at,
    )
    .select_from(
        image_repositories
        .join(image_namespaces, image_repositories.c.namespace_id == image_namespaces.c.id)
        .join(image_registries, image_namespaces.c.registry_id == image_registries.c.id)
    )
)
```

Remove registry credential reads/writes and load namespace credentials in
`_namespace()`. Before insert/update, query the corresponding unique key and
raise `ValueError("image namespace already exists")` or
`ValueError("image repository already exists")`; this keeps duplicates on the
specified HTTP 422 path instead of leaking `IntegrityError`.

- [ ] **Step 5: Run repository tests and verify GREEN**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_image_registries.ImageRegistryRepositoryTests -v
```

Expected: all repository tests pass after updating existing fixtures to create
namespaces explicitly.

- [ ] **Step 6: Commit**

```bash
git add app/db/schema.py app/image_registries/domain.py \
  app/image_registries/repositories.py tests/test_image_registries.py
git commit -m "refactor: scope registry credentials to namespaces"
```

### Task 2: Add Namespace Lifecycle and Deletion Guards

**Files:**
- Modify: `app/image_registries/domain.py`
- Modify: `app/image_registries/repositories.py`
- Modify: `app/image_registries/services.py`
- Modify: `app/deployments/wiring.py`
- Modify: `tests/test_image_registries.py`
- Modify: `tests/test_deployments.py`

- [ ] **Step 1: Write failing service-rule tests**

Add:

```python
def test_namespace_update_preserves_password_when_password_is_empty(self) -> None:
    registry = self.service.create_registry("Aliyun", "aliyun_acr", "crpi.example.com")
    namespace = self.service.create_namespace(
        registry.id, "billing", "user", "secret"
    )

    updated = self.service.update_namespace(
        namespace.id, registry.id, "billing-renamed", "new-user", ""
    )

    self.assertEqual(updated.username, "new-user")
    self.assertEqual(updated.password, "secret")


def test_non_empty_namespace_cannot_be_deleted(self) -> None:
    registry = self.service.create_registry("Aliyun", "aliyun_acr", "crpi.example.com")
    namespace = self.service.create_namespace(registry.id, "billing", "user", "secret")
    self.service.create_repository(namespace.id, "api")

    with self.assertRaisesRegex(ValueError, "image namespace contains repositories"):
        self.service.delete_namespace(namespace.id)
```

In `tests/test_deployments.py`, add:

```python
def test_repository_used_by_service_cannot_be_deleted(self) -> None:
    service = self.create_service(image_repository_id=self.image_repository.id)

    with self.assertRaisesRegex(
        ValueError,
        f"image repository is used by service: {service.name}",
    ):
        self.image_registry_service.delete_repository(self.image_repository.id)
```

- [ ] **Step 2: Run rule tests and verify RED**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_image_registries.ImageRegistryServiceTests.test_namespace_update_preserves_password_when_password_is_empty \
  tests.test_image_registries.ImageRegistryServiceTests.test_non_empty_namespace_cannot_be_deleted \
  tests.test_deployments.DeploymentServiceTests.test_repository_used_by_service_cannot_be_deleted -v
```

Expected: failures because namespace lifecycle and service-reference guards are
not implemented.

- [ ] **Step 3: Add associated service and repository-count read models**

Add:

```python
@dataclass(frozen=True)
class AssociatedService:
    id: str
    project_id: str
    project_name: str
    name: str


class ImageRegistryConflictError(ValueError):
    pass


class NamespaceNotEmptyError(ImageRegistryConflictError):
    pass


class RepositoryInUseError(ImageRegistryConflictError):
    def __init__(self, services: list[AssociatedService]) -> None:
        self.services = services
        names = ", ".join(item.name for item in services)
        super().__init__(f"image repository is used by service: {names}")
```

Add repository methods:

```python
def count_repositories(self, namespace_id: str) -> int: ...
def list_associated_services(self, repository_id: str) -> list[AssociatedService]: ...
```

Implement `list_associated_services` by joining `services` to `projects` on
`project_id` and filtering `services.c.image_repository_id`.

- [ ] **Step 4: Implement service lifecycle rules**

Use these public signatures:

```python
def create_namespace(
    self,
    registry_id: str,
    name: str,
    username: str = "",
    password: str = "",
) -> ImageNamespace: ...

def update_namespace(
    self,
    namespace_id: str,
    registry_id: str,
    name: str,
    username: str = "",
    password: str = "",
) -> ImageNamespace: ...

def delete_namespace(self, namespace_id: str) -> bool:
    self._require_namespace(namespace_id)
    if self.repository.count_repositories(namespace_id):
        raise NamespaceNotEmptyError("image namespace contains repositories")
    return self.repository.delete_namespace(namespace_id)

def create_repository(self, namespace_id: str, name: str) -> ImageRepository: ...

def update_repository(
    self,
    repository_id: str,
    namespace_id: str,
    name: str,
) -> ImageRepository: ...

def delete_repository(self, repository_id: str) -> bool:
    self._require_repository(repository_id)
    services = self.repository.list_associated_services(repository_id)
    if services:
        raise RepositoryInUseError(services)
    return self.repository.delete_repository(repository_id)
```

Remove `delete_registry()` from the service and stop exposing registry deletion
through wiring consumers.

- [ ] **Step 5: Run focused and deployment tests**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_image_registries.ImageRegistryServiceTests \
  tests.test_deployments.DeploymentServiceTests -v
```

Expected: all tests pass, including existing repository path resolution.

- [ ] **Step 6: Commit**

```bash
git add app/image_registries/domain.py app/image_registries/repositories.py \
  app/image_registries/services.py app/deployments/wiring.py \
  tests/test_image_registries.py tests/test_deployments.py
git commit -m "feat: manage namespace credentials and deletion guards"
```

### Task 3: Authenticate Tag Sync with Namespace Credentials

**Files:**
- Modify: `app/image_registries/clients.py`
- Modify: `app/image_registries/services.py`
- Modify: `tests/test_image_registries.py`

- [ ] **Step 1: Write failing authentication tests**

Change client tests to construct credentials on `ImageNamespace` and add:

```python
def test_token_request_uses_namespace_credentials(self) -> None:
    namespace = ImageNamespace(
        id="namespace-1",
        registry_id=self.registry.id,
        name="personal_demos",
        username="namespace-user",
        password="namespace-secret",
    )

    client = AliyunAcrRegistryClient(urlopen_func=self.urlopen)
    client.list_tag_metadata(self.registry, namespace, self.repository)

    token_request = self.requests[0]
    expected = b64encode(b"namespace-user:namespace-secret").decode("ascii")
    self.assertEqual(
        token_request.get_header("Authorization"),
        f"Basic {expected}",
    )
```

Update the fake client contract:

```python
def list_tag_metadata(
    self,
    registry: ImageRegistry,
    namespace: ImageNamespace,
    repository: ImageRepository,
) -> list[ImageTagMetadata]:
    self.credentials = (namespace.username, namespace.password)
    return self.tags
```

- [ ] **Step 2: Run client tests and verify RED**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_image_registries.AliyunAcrRegistryClientTests.test_token_request_uses_namespace_credentials \
  tests.test_image_registries.ImageRegistryServiceTests.test_sync_tags_uses_registry_client_and_persists_metadata -v
```

Expected: signature mismatch or missing namespace credentials.

- [ ] **Step 3: Change the registry client contract**

Use:

```python
class RegistryClient(Protocol):
    def list_tag_metadata(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> list[ImageTagMetadata]: ...
```

Update `AliyunAcrRegistryClient.list_tag_metadata()` and `_fetch_token()` to
accept `namespace`. Encode:

```python
credentials = f"{namespace.username}:{namespace.password}".encode("utf-8")
```

Keep the token scope based on `repository.namespace/repository.name`.

- [ ] **Step 4: Resolve namespace during synchronization**

Implement:

```python
def sync_tags(self, repository_id: str) -> list[ImageTag]:
    image_repository = self._require_repository(repository_id)
    namespace = self._require_namespace(image_repository.namespace_id)
    registry = self._require_registry(namespace.registry_id)
    client = self.client_factory(registry)
    tag_metadata = client.list_tag_metadata(
        registry,
        namespace,
        image_repository,
    )
    return self.repository.replace_tags(image_repository.id, list(tag_metadata))
```

- [ ] **Step 5: Run all image registry tests**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_image_registries -v
```

Expected: all client, persistence, and service tests pass.

- [ ] **Step 6: Commit**

```bash
git add app/image_registries/clients.py app/image_registries/services.py \
  tests/test_image_registries.py
git commit -m "refactor: authenticate registries by namespace"
```

### Task 4: Expose Catalog, Namespace, and Repository Detail APIs

**Files:**
- Modify: `app/image_registries/domain.py`
- Modify: `app/image_registries/repositories.py`
- Modify: `app/image_registries/services.py`
- Modify: `app/image_registries/__init__.py`
- Modify: `app/schemas/rest.py`
- Modify: `app/api/routes.py`
- Modify: `tests/test_image_registries.py`

- [ ] **Step 1: Write failing API tests**

Add:

```python
def test_catalog_and_repository_detail_hide_namespace_password(self) -> None:
    registry = self.service.create_registry(
        "Aliyun", "aliyun_acr", "catalog.registry.example.com"
    )
    namespace = self.service.create_namespace(
        registry.id, "billing", "catalog-user", "catalog-secret"
    )
    repository = self.service.create_repository(namespace.id, "api")

    with patch.object(routes, "image_registry_service", self.service):
        catalog = asyncio.run(routes.get_image_registry_catalog_endpoint())
        detail = asyncio.run(
            routes.get_image_repository_endpoint(repository.id)
        )

    namespace_view = catalog.items[0].namespaces[0]
    self.assertEqual(namespace_view.username, "catalog-user")
    self.assertTrue(namespace_view.has_password)
    self.assertNotIn("catalog-secret", str(catalog))
    self.assertEqual(detail.repository.full_name, "catalog.registry.example.com/billing/api")


def test_registry_delete_route_is_not_registered(self) -> None:
    routes_for_registries = {
        (route.path, method)
        for route in routes.router.routes
        for method in route.methods
        if "image-registries" in route.path
    }
    self.assertNotIn(
        ("/image-registries/{registry_id}", "DELETE"),
        routes_for_registries,
    )
```

- [ ] **Step 2: Run API tests and verify RED**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_image_registries.ImageRegistryApiTests.test_catalog_and_repository_detail_hide_namespace_password \
  tests.test_image_registries.ImageRegistryApiTests.test_registry_delete_route_is_not_registered -v
```

Expected: missing catalog/detail endpoints and the old delete route remains.

- [ ] **Step 3: Add catalog and detail domain read models**

Add:

```python
@dataclass
class ImageCatalogNamespace:
    namespace: ImageNamespace
    repositories: list[ImageRepository] = field(default_factory=list)


@dataclass
class ImageCatalogRegistry:
    registry: ImageRegistry
    namespaces: list[ImageCatalogNamespace] = field(default_factory=list)


@dataclass
class ImageRepositoryDetail:
    repository: ImageRepository
    namespace: ImageNamespace
    registry: ImageRegistry
    services: list[AssociatedService] = field(default_factory=list)
```

Build the catalog in the service from ordered registry, namespace, and
repository queries. Build detail from the repository's parent records and
`list_associated_services()`.

- [ ] **Step 4: Add REST models**

Define:

```python
class ImageRegistryPayload(BaseModel):
    name: str = Field(..., max_length=120)
    registry_type: str = Field(default="aliyun_acr", max_length=60)
    registry_url: str = Field(..., max_length=500)
    auth_config: dict[str, str] = Field(default_factory=dict)


class ImageNamespacePayload(BaseModel):
    registry_id: str = Field(..., max_length=64)
    name: str = Field(..., max_length=300)
    username: str = Field(default="", max_length=300)
    password: str = Field(default="", max_length=1000)


class ImageNamespaceView(BaseModel):
    id: str
    registry_id: str
    name: str
    username: str
    has_password: bool
    repository_count: int = 0
    created_at: datetime
    updated_at: datetime


class ImageRepositoryPayload(BaseModel):
    namespace_id: str = Field(..., max_length=64)
    name: str = Field(..., max_length=300)


class AssociatedServiceView(BaseModel):
    id: str
    project_id: str
    project_name: str
    name: str
```

Add nested catalog views and `ImageRepositoryDetailView` containing
`repository`, `namespace`, `registry`, and `services`.

- [ ] **Step 5: Add and remove routes**

Add:

```python
@router.get("/image-registry-catalog", response_model=ImageRegistryCatalogResponse)
async def get_image_registry_catalog_endpoint() -> ImageRegistryCatalogResponse:
    return _image_registry_catalog_response(
        image_registry_service.get_catalog()
    )

@router.post("/image-namespaces", response_model=ImageNamespaceView)
async def create_image_namespace_endpoint(
    body: ImageNamespacePayload,
) -> ImageNamespaceView:
    try:
        return _image_namespace_view(
            image_registry_service.create_namespace(**body.model_dump()),
            repository_count=0,
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)

@router.put("/image-namespaces/{namespace_id}", response_model=ImageNamespaceView)
async def update_image_namespace_endpoint(
    namespace_id: str,
    body: ImageNamespacePayload,
) -> ImageNamespaceView:
    try:
        namespace = image_registry_service.update_namespace(
            namespace_id,
            **body.model_dump(),
        )
        return _image_namespace_view(
            namespace,
            repository_count=image_registry_service.count_repositories(
                namespace.id
            ),
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)

@router.delete("/image-namespaces/{namespace_id}")
async def delete_image_namespace_endpoint(namespace_id: str) -> dict:
    try:
        image_registry_service.delete_namespace(namespace_id)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return {"ok": True}

@router.get(
    "/image-repositories/{repository_id}",
    response_model=ImageRepositoryDetailView,
)
async def get_image_repository_endpoint(
    repository_id: str,
) -> ImageRepositoryDetailView:
    try:
        return _image_repository_detail_view(
            image_registry_service.get_repository_detail(repository_id)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
```

Remove `delete_image_registry_endpoint`. Update repository mutation routes to
use `namespace_id`.

Map conflicts structurally rather than by string matching:

```python
def _map_domain_error(exc: Exception) -> HTTPException:
    message = str(exc)
    if isinstance(exc, KeyError):
        return HTTPException(status_code=404, detail=message.strip("'"))
    if isinstance(exc, RepositoryInUseError):
        return HTTPException(
            status_code=409,
            detail={
                "message": message,
                "services": [
                    {
                        "id": item.id,
                        "project_id": item.project_id,
                        "project_name": item.project_name,
                        "name": item.name,
                    }
                    for item in exc.services
                ],
            },
        )
    if isinstance(exc, NamespaceNotEmptyError):
        return HTTPException(status_code=409, detail=message)
    if "already running" in message:
        return HTTPException(status_code=409, detail=message)
    if "offline" in message:
        return HTTPException(status_code=503, detail=message)
    return HTTPException(status_code=422, detail=message)
```

- [ ] **Step 6: Run API and deployment tests**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_image_registries tests.test_deployments -v
```

Expected: all tests pass.

- [ ] **Step 7: Commit**

```bash
git add app/image_registries/domain.py app/image_registries/repositories.py \
  app/image_registries/services.py app/image_registries/__init__.py \
  app/schemas/rest.py app/api/routes.py tests/test_image_registries.py
git commit -m "feat: expose image registry catalog and details"
```

### Task 5: Add Frontend Contracts and Tag Row Spans

**Files:**
- Modify: `frontend/src/api/imageRegistries.ts`
- Create: `frontend/src/features/image-registries/model/tagRows.ts`

- [ ] **Step 1: Rewrite frontend API contracts**

Expose:

```typescript
export interface ImageRegistry {
  id: string
  name: string
  registry_type: string
  registry_url: string
  auth_config: Record<string, string>
  created_at: string
  updated_at: string
}

export interface ImageNamespace {
  id: string
  registry_id: string
  name: string
  username: string
  has_password: boolean
  repository_count: number
  created_at: string
  updated_at: string
}

export interface ImageRepositoryPayload {
  namespace_id: string
  name: string
}

export interface ImageRegistryCatalogItem extends ImageRegistry {
  namespaces: Array<ImageNamespace & { repositories: ImageRepository[] }>
}

export interface AssociatedService {
  id: string
  project_id: string
  project_name: string
  name: string
}

export interface ImageRepositoryDetail {
  repository: ImageRepository
  namespace: ImageNamespace
  registry: ImageRegistry
  services: AssociatedService[]
}
```

Add fetch/create/update/delete functions matching the Task 4 endpoints. Remove
`deleteImageRegistry`.

- [ ] **Step 2: Run type checking and verify RED**

Run:

```bash
cd frontend
npx vue-tsc --noEmit
```

Expected: failures in `ImageRegistryList.vue` because it still imports the
removed registry credential/delete APIs and sends the old repository payload.

- [ ] **Step 3: Implement the pure row helper**

Create:

```typescript
import type { ImageTag } from '@/api/imageRegistries'

export interface ImageTagRow {
  key: string
  tag: string
  tagRowspan: number
  digest: string
  platform: string
  size_bytes: number
  created_at?: string | null
}

export function buildImageTagRows(tags: ImageTag[]): ImageTagRow[] {
  return tags.flatMap(tag => {
    const platforms = tag.platforms.length
      ? tag.platforms
      : [{ digest: '', platform: '-', size_bytes: 0, created_at: null }]

    return platforms.map((platform, index) => ({
      key: `${tag.id}:${platform.platform}:${platform.digest}:${index}`,
      tag: tag.tag,
      tagRowspan: index === 0 ? platforms.length : 0,
      ...platform,
    }))
  })
}
```

- [ ] **Step 4: Run type checking**

Run:

```bash
cd frontend
npx vue-tsc --noEmit
```

Expected: failures remain only in the old `ImageRegistryList.vue`, which Task 6
replaces. The API module and row helper have no type errors.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/api/imageRegistries.ts \
  frontend/src/features/image-registries/model/tagRows.ts
git commit -m "feat: add image registry frontend models"
```

### Task 6: Build the Hierarchical Catalog Page

**Files:**
- Rewrite: `frontend/src/views/ImageRegistryList.vue`

- [ ] **Step 1: Define the page behavior before implementation**

The rewritten component must satisfy these observable conditions:

```text
- one page-level "新增镜像源" action
- every registry row has "编辑" and "新增命名空间"
- registry rows never render a delete action
- every namespace row has "编辑" and "新增仓库"
- namespace delete renders only when repository_count === 0
- repository names navigate to image-repository-detail
- repository rows have edit and delete actions
- repository create/edit forms select namespace_id from existing namespaces
```

Use the API types from Task 5 so TypeScript enforces the new payload shape.

- [ ] **Step 2: Implement catalog loading and mutation state**

Use one catalog request:

```typescript
const catalog = ref<ImageRegistryCatalogItem[]>([])

async function loadCatalog() {
  loading.value = true
  try {
    catalog.value = await fetchImageRegistryCatalog()
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载镜像仓库失败'))
  } finally {
    loading.value = false
  }
}
```

Use separate reactive forms for registry, namespace, and repository. Editing
prefills the selected object; successful mutations close the dialog and call
`loadCatalog()`.

- [ ] **Step 3: Implement the approved hierarchy**

Render:

```vue
<section
  v-for="registry in catalog"
  :key="registry.id"
  class="registry-group"
>
  <header class="registry-row">
    <button class="row-main" @click="toggleRegistry(registry.id)">
      <el-icon><ArrowRight /></el-icon>
      <span>{{ registry.name }}</span>
      <small>{{ registry.registry_url }}</small>
    </button>
    <div class="row-actions">
      <el-button text @click="openRegistryDialog(registry)">编辑</el-button>
      <el-button text type="primary" @click="openNamespaceDialog(registry.id)">
        新增命名空间
      </el-button>
    </div>
  </header>

  <div v-if="expandedRegistries.has(registry.id)" class="namespace-list">
    <section
      v-for="namespace in registry.namespaces"
      :key="namespace.id"
      class="namespace-group"
    >
      <!-- namespace actions and repository rows -->
    </section>
  </div>
</section>
```

Use `router.push({ name: 'image-repository-detail', params: { repositoryId } })`
for repository navigation. Stop event propagation on edit/delete buttons.

- [ ] **Step 4: Implement dialogs and deletion confirmation**

Registry dialog fields: name, type, URL. Namespace dialog fields: registry,
name, username, password. Repository dialog fields: namespace and name.

For repository deletion, show the backend conflict message unchanged so users
see associated service names. Make the shared frontend error helper accept both
string and structured FastAPI details:

```typescript
function errorMessage(error: any, fallback: string) {
  const detail = error?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (detail?.message) return detail.message
  return error?.message || fallback
}
```

- [ ] **Step 5: Run frontend type check**

Run:

```bash
cd frontend
npx vue-tsc --noEmit
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/views/ImageRegistryList.vue
git commit -m "feat: redesign image registry catalog"
```

### Task 7: Build the Repository Detail Page

**Files:**
- Create: `frontend/src/views/ImageRepositoryDetail.vue`
- Modify: `frontend/src/router/index.ts`

- [ ] **Step 1: Register the detail route**

Add:

```typescript
import ImageRepositoryDetail from '@/views/ImageRepositoryDetail.vue'

{
  path: '/image-registries/repositories/:repositoryId',
  name: 'image-repository-detail',
  component: ImageRepositoryDetail,
  props: true,
},
```

Place it after the catalog route; the static `repositories` segment prevents
ambiguity.

- [ ] **Step 2: Implement independent detail and tag loading**

Use:

```typescript
const detail = ref<ImageRepositoryDetail | null>(null)
const tags = ref<ImageTag[]>([])
const notFound = ref(false)

const tagRows = computed(() => buildImageTagRows(tags.value))

async function loadPage() {
  loading.value = true
  notFound.value = false
  try {
    ;[detail.value, tags.value] = await Promise.all([
      fetchImageRepositoryDetail(props.repositoryId),
      fetchImageTags(props.repositoryId),
    ])
  } catch (error: any) {
    if (error?.response?.status === 404) notFound.value = true
    else ElMessage.error(errorMessage(error, '加载仓库详情失败'))
  } finally {
    loading.value = false
  }
}
```

- [ ] **Step 3: Render associated services**

Each service link uses:

```vue
<router-link
  :to="{
    name: 'service-detail',
    params: {
      projectId: service.project_id,
      serviceId: service.id,
    },
  }"
>
  {{ service.name }}
</router-link>
```

Display `project_name` as secondary context. Render an empty state when no
service is associated.

- [ ] **Step 4: Render the merged Tag table**

Use:

```typescript
function tagSpanMethod({
  row,
  columnIndex,
}: {
  row: ImageTagRow
  columnIndex: number
}) {
  if (columnIndex !== 0) return [1, 1]
  return row.tagRowspan ? [row.tagRowspan, 1] : [0, 0]
}
```

Render only Tag, Platform, Size, and Build Time columns:

```vue
<el-table
  :data="tagRows"
  row-key="key"
  :span-method="tagSpanMethod"
  stripe
  border
>
  <el-table-column prop="tag" label="Tag" min-width="160" />
  <el-table-column prop="platform" label="平台" min-width="150" />
  <el-table-column label="大小" width="120">
    <template #default="{ row }">{{ formatSize(row.size_bytes) }}</template>
  </el-table-column>
  <el-table-column label="构建时间" min-width="190">
    <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
  </el-table-column>
</el-table>
```

Do not render `synced_at`.

- [ ] **Step 5: Implement sync and not-found behavior**

Sync replaces only `tags.value`:

```typescript
async function syncTags() {
  syncing.value = true
  try {
    tags.value = await syncImageTags(props.repositoryId)
    ElMessage.success('Tag 已同步')
  } catch (error) {
    ElMessage.error(errorMessage(error, '同步 Tag 失败'))
  } finally {
    syncing.value = false
  }
}
```

The 404 state includes a button routing to `{ name: 'image-registries' }`.

- [ ] **Step 6: Run frontend tests and production build**

Run:

```bash
cd frontend
npm run build
```

Expected: Vite emits the production bundle without type errors.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/views/ImageRepositoryDetail.vue frontend/src/router/index.ts
git commit -m "feat: add image repository detail page"
```

### Task 8: Full Verification and Cleanup

**Files:**
- Modify only files required to fix failures found by verification.

- [ ] **Step 1: Run the complete backend suite**

Run:

```bash
conda run -n devops-control-plane python -m unittest discover -s tests -v
```

Expected: all tests pass.

- [ ] **Step 2: Run the complete frontend verification**

Run:

```bash
cd frontend
npm run build
```

Expected: the production build succeeds.

- [ ] **Step 3: Check the final diff**

Run:

```bash
git diff --check
git status --short
```

Expected: no whitespace errors. Existing unrelated user changes remain
untouched; only image-registry redesign files and this plan are part of the
task.

- [ ] **Step 4: Perform a focused browser smoke test**

Start the backend with the required environment and the frontend development
server, then verify:

```text
1. /image-registries renders Registry -> Namespace -> Repository.
2. Registry rows have no delete action.
3. A non-empty namespace has no delete action.
4. Creating a repository requires an existing namespace.
5. Clicking a repository opens its detail route.
6. Associated services link to service detail routes.
7. One multi-platform tag renders one merged Tag cell.
8. The Tag table has no synchronization-time column.
```

- [ ] **Step 5: Commit verification fixes if any**

If verification required code changes:

```bash
git add app/image_registries app/api/routes.py app/schemas/rest.py \
  frontend/src/api/imageRegistries.ts \
  frontend/src/features/image-registries/model/tagRows.ts \
  frontend/src/views/ImageRegistryList.vue \
  frontend/src/views/ImageRepositoryDetail.vue frontend/src/router/index.ts
git commit -m "fix: finalize image registry redesign"
```

If verification required no changes, do not create an empty commit.
