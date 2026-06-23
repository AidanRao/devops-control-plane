# Image Registry Management Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a "镜像仓库" module that manages provider-level registry credentials, configured repositories, synced tag metadata, and forces services to use registered repositories.

**Architecture:** Add a focused image registry domain beside `app/deployments`, with dataclasses, repository protocols, SQLAlchemy persistence, service validation, and Docker Registry client adapters. Update deployment services to resolve images through repository IDs, then wire API and Vue screens around the new contract.

**Tech Stack:** Python 3.11, FastAPI, SQLAlchemy Core, Pydantic, unittest/pytest-compatible tests, Vue 3, TypeScript, Element Plus, axios.

---

## File Structure

- Create `app/image_registries/domain.py`: dataclasses for registries, namespaces, repositories, tag metadata, and image reference parsing.
- Create `app/image_registries/repositories.py`: repository protocols and SQLAlchemy persistence for the new tables.
- Create `app/image_registries/clients.py`: registry client protocol, Aliyun ACR implementation, manifest parsing helpers, and client factory.
- Create `app/image_registries/services.py`: application service for CRUD, repository lookup, tag sync, and image resolution.
- Create `app/image_registries/__init__.py`: exports and singleton wiring.
- Modify `app/db/schema.py`: add image registry tables and replace service `image_repository` with `image_repository_id`.
- Modify `app/deployments/domain.py`: add `image_repository_id` and keep resolved `image_repository` for views.
- Modify `app/deployments/repositories.py`: persist `image_repository_id`.
- Modify `app/deployments/services.py`: validate repository IDs, compose import lookup, deploy/build image resolution.
- Modify `app/deployments/wiring.py`: inject `image_registry_service` into service/deployment/build services.
- Modify `app/api/routes.py` and `app/schemas/rest.py`: add image registry API schemas and endpoints, update service payloads.
- Create `tests/test_image_registries.py`: domain, persistence, service, client, and API coverage.
- Modify `tests/test_deployments.py`: update fixtures and assertions for repository IDs.
- Create `frontend/src/api/imageRegistries.ts`: frontend API client and types.
- Create `frontend/src/views/ImageRegistryList.vue`: registry/repository/tag management page.
- Modify `frontend/src/router/index.ts`: add `/image-registries`.
- Modify `frontend/src/components/Sidebar.vue`: add "镜像仓库".
- Modify `frontend/src/api/deployments.ts`: service payload/view contract changes.
- Modify `frontend/src/components/ServiceConfigDialog.vue`, `frontend/src/components/service-config/BasicInfoSection.vue`, and `frontend/src/features/services/config/model/serviceConfigForm.ts`: use repository select.
- Modify service detail components that display `image_repository`: ensure they keep using the resolved full path.

## Task 1: Domain and Image Reference Parsing

**Files:**
- Create: `app/image_registries/domain.py`
- Create: `app/image_registries/__init__.py`
- Test: `tests/test_image_registries.py`

- [ ] **Step 1: Write failing domain tests**

Add this to `tests/test_image_registries.py`:

```python
import unittest

from app.image_registries.domain import (
    ImageRegistry,
    ImageRepository,
    parse_image_reference,
)


class ImageRegistryDomainTests(unittest.TestCase):
    def test_parse_image_reference_strips_tag_and_digest(self) -> None:
        parsed = parse_image_reference(
            "crpi-cayqrvwyllekrteg.cn-beijing.personal.cr.aliyuncs.com/"
            "personal_demos/test-case-generate:20260623@sha256:abc"
        )

        self.assertEqual(parsed.registry_url, "crpi-cayqrvwyllekrteg.cn-beijing.personal.cr.aliyuncs.com")
        self.assertEqual(parsed.namespace, "personal_demos")
        self.assertEqual(parsed.repository, "test-case-generate")
        self.assertEqual(
            parsed.full_name,
            "crpi-cayqrvwyllekrteg.cn-beijing.personal.cr.aliyuncs.com/personal_demos/test-case-generate",
        )

    def test_parse_image_reference_requires_three_levels(self) -> None:
        with self.assertRaisesRegex(ValueError, "image reference must include registry, namespace, and repository"):
            parse_image_reference("nginx:latest")

    def test_image_repository_full_name_uses_registry_namespace_and_name(self) -> None:
        registry = ImageRegistry(
            id="registry-1",
            name="Aliyun Personal",
            registry_type="aliyun_acr",
            registry_url="crpi.example.com",
            username="user",
            password="secret",
        )
        repository = ImageRepository(
            id="repo-1",
            registry_id=registry.id,
            namespace_id="namespace-1",
            namespace="personal_demos",
            name="test-case-generate",
            registry_url=registry.registry_url,
        )

        self.assertEqual(repository.full_name, "crpi.example.com/personal_demos/test-case-generate")
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_image_registries.ImageRegistryDomainTests -v
```

Expected: FAIL or ERROR because `app.image_registries.domain` does not exist.

- [ ] **Step 3: Implement minimal domain code**

Create `app/image_registries/domain.py`:

```python
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class ImageReference:
    registry_url: str
    namespace: str
    repository: str

    @property
    def full_name(self) -> str:
        return f"{self.registry_url}/{self.namespace}/{self.repository}"


@dataclass
class ImageRegistry:
    id: str
    name: str
    registry_type: str
    registry_url: str
    username: str = ""
    password: str = ""
    auth_config: dict[str, str] = field(default_factory=dict)
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)


@dataclass
class ImageNamespace:
    id: str
    registry_id: str
    name: str
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)


@dataclass
class ImageRepository:
    id: str
    registry_id: str
    namespace_id: str
    namespace: str
    name: str
    registry_url: str
    last_synced_at: Optional[datetime] = None
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)

    @property
    def full_name(self) -> str:
        return f"{self.registry_url}/{self.namespace}/{self.name}"


@dataclass
class ImageTag:
    id: str
    repository_id: str
    tag: str
    digest: str = ""
    size_bytes: int = 0
    created_at: Optional[datetime] = None
    platform: str = "-"
    synced_at: datetime = field(default_factory=utcnow)


@dataclass
class ImageTagMetadata:
    tag: str
    digest: str = ""
    size_bytes: int = 0
    created_at: Optional[datetime] = None
    platform: str = "-"


def parse_image_reference(value: str) -> ImageReference:
    cleaned = str(value or "").strip()
    without_digest = cleaned.split("@", 1)[0]
    slash_index = without_digest.rfind("/")
    tag_index = without_digest.rfind(":")
    without_tag = without_digest[:tag_index] if tag_index > slash_index else without_digest
    parts = [part for part in without_tag.split("/") if part]
    if len(parts) != 3:
        raise ValueError("image reference must include registry, namespace, and repository")
    return ImageReference(registry_url=parts[0], namespace=parts[1], repository=parts[2])
```

Create `app/image_registries/__init__.py`:

```python
from .domain import (
    ImageNamespace,
    ImageReference,
    ImageRegistry,
    ImageRepository,
    ImageTag,
    ImageTagMetadata,
    parse_image_reference,
)

__all__ = [
    "ImageNamespace",
    "ImageReference",
    "ImageRegistry",
    "ImageRepository",
    "ImageTag",
    "ImageTagMetadata",
    "parse_image_reference",
]
```

- [ ] **Step 4: Run test to verify it passes**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_image_registries.ImageRegistryDomainTests -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/image_registries/domain.py app/image_registries/__init__.py tests/test_image_registries.py
git commit -m "feat: add image registry domain"
```

## Task 2: Persistence for Registries, Namespaces, Repositories, and Tags

**Files:**
- Modify: `app/db/schema.py`
- Create: `app/image_registries/repositories.py`
- Test: `tests/test_image_registries.py`

- [ ] **Step 1: Write failing repository tests**

Append to `tests/test_image_registries.py`:

```python
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.schema import metadata
from app.image_registries.domain import ImageRegistry, ImageTagMetadata
from app.image_registries.repositories import PostgresImageRegistryRepository


class ImageRegistryRepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:", future=True)
        metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine, future=True)
        self.repository = PostgresImageRegistryRepository(self.session_factory)

    def test_saves_repository_and_reuses_namespace(self) -> None:
        registry = self.repository.save_registry(
            ImageRegistry(
                id="registry-1",
                name="Aliyun",
                registry_type="aliyun_acr",
                registry_url="crpi.example.com",
                username="user",
                password="secret",
            )
        )

        first = self.repository.save_repository(registry.id, "personal_demos", "api")
        second = self.repository.save_repository(registry.id, "personal_demos", "worker")
        namespaces = self.repository.list_namespaces(registry.id)

        self.assertEqual(first.full_name, "crpi.example.com/personal_demos/api")
        self.assertEqual(second.namespace_id, first.namespace_id)
        self.assertEqual([item.name for item in namespaces], ["personal_demos"])

    def test_replaces_synced_tags_for_repository(self) -> None:
        registry = self.repository.save_registry(
            ImageRegistry(
                id="registry-1",
                name="Aliyun",
                registry_type="aliyun_acr",
                registry_url="crpi.example.com",
            )
        )
        image_repository = self.repository.save_repository(registry.id, "personal_demos", "api")

        self.repository.replace_tags(
            image_repository.id,
            [
                ImageTagMetadata(tag="latest", digest="sha256:a", size_bytes=1048576, platform="linux/amd64"),
                ImageTagMetadata(tag="stable", digest="sha256:b", size_bytes=2097152, platform="linux/arm64"),
            ],
        )

        tags = self.repository.list_tags(image_repository.id)
        refreshed = self.repository.get_repository(image_repository.id)
        self.assertEqual([tag.tag for tag in tags], ["latest", "stable"])
        self.assertEqual(tags[0].size_bytes, 1048576)
        self.assertIsNotNone(refreshed.last_synced_at)
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_image_registries.ImageRegistryRepositoryTests -v
```

Expected: FAIL or ERROR because the schema tables and repository class do not exist.

- [ ] **Step 3: Add schema tables**

Modify `app/db/schema.py` to add these tables before `projects`:

```python
image_registries = Table(
    "image_registries",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("name", String(120), nullable=False),
    Column("registry_type", String(60), nullable=False),
    Column("registry_url", String(500), nullable=False, unique=True),
    Column("username", String(300), nullable=False, default=""),
    Column("password", Text, nullable=False, default=""),
    Column("auth_config", JSON, nullable=False, default=dict),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

image_namespaces = Table(
    "image_namespaces",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("registry_id", String(64), ForeignKey("image_registries.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("name", String(300), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

image_repositories = Table(
    "image_repositories",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("registry_id", String(64), ForeignKey("image_registries.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("namespace_id", String(64), ForeignKey("image_namespaces.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("name", String(300), nullable=False),
    Column("last_synced_at", DateTime(timezone=True), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

image_tags = Table(
    "image_tags",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("repository_id", String(64), ForeignKey("image_repositories.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("tag", String(300), nullable=False),
    Column("digest", String(300), nullable=False, default=""),
    Column("size_bytes", Integer, nullable=False, default=0),
    Column("image_created_at", DateTime(timezone=True), nullable=True),
    Column("platform", String(120), nullable=False, default="-"),
    Column("synced_at", DateTime(timezone=True), nullable=False),
)
```

- [ ] **Step 4: Implement SQLAlchemy repository**

Create `app/image_registries/repositories.py` with protocols and `PostgresImageRegistryRepository`. Include these public methods:

```python
class ImageRegistryRepository(Protocol):
    def list_registries(self) -> list[ImageRegistry]: ...
    def get_registry(self, registry_id: str) -> Optional[ImageRegistry]: ...
    def save_registry(self, registry: ImageRegistry) -> ImageRegistry: ...
    def delete_registry(self, registry_id: str) -> bool: ...
    def list_namespaces(self, registry_id: str) -> list[ImageNamespace]: ...
    def save_repository(self, registry_id: str, namespace: str, name: str, repository_id: str | None = None) -> ImageRepository: ...
    def list_repositories(self, registry_id: str | None = None) -> list[ImageRepository]: ...
    def get_repository(self, repository_id: str) -> Optional[ImageRepository]: ...
    def find_repository(self, registry_url: str, namespace: str, name: str) -> Optional[ImageRepository]: ...
    def delete_repository(self, repository_id: str) -> bool: ...
    def replace_tags(self, repository_id: str, tags: list[ImageTagMetadata]) -> list[ImageTag]: ...
    def list_tags(self, repository_id: str) -> list[ImageTag]: ...
```

Implementation details:

```python
def _repository_from_row(self, session, row) -> ImageRepository:
    registry_row = session.execute(select(image_registries).where(image_registries.c.id == row["registry_id"])).mappings().first()
    namespace_row = session.execute(select(image_namespaces).where(image_namespaces.c.id == row["namespace_id"])).mappings().first()
    return ImageRepository(
        id=row["id"],
        registry_id=row["registry_id"],
        namespace_id=row["namespace_id"],
        namespace=namespace_row["name"],
        name=row["name"],
        registry_url=registry_row["registry_url"],
        last_synced_at=row["last_synced_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )
```

Use delete-then-insert to match existing repository style.

- [ ] **Step 5: Run repository tests**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_image_registries.ImageRegistryRepositoryTests -v
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add app/db/schema.py app/image_registries/repositories.py tests/test_image_registries.py
git commit -m "feat: persist image registries"
```

## Task 3: Registry Service and Tag Sync

**Files:**
- Create: `app/image_registries/services.py`
- Modify: `app/image_registries/__init__.py`
- Test: `tests/test_image_registries.py`

- [ ] **Step 1: Write failing service tests**

Append to `tests/test_image_registries.py`:

```python
from app.image_registries.services import ImageRegistryService


class FakeRegistryClient:
    def __init__(self, tags: list[ImageTagMetadata]) -> None:
        self.tags = tags

    def list_tag_metadata(self, registry: ImageRegistry, repository):
        return self.tags


class ImageRegistryServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:", future=True)
        metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine, future=True)
        self.repository = PostgresImageRegistryRepository(self.session_factory)
        self.service = ImageRegistryService(
            self.repository,
            client_factory=lambda registry: FakeRegistryClient(
                [ImageTagMetadata(tag="latest", digest="sha256:a", size_bytes=1024, platform="linux/amd64")]
            ),
        )

    def test_creates_registry_and_repository_then_resolves_image(self) -> None:
        registry = self.service.create_registry(
            name="Aliyun",
            registry_type="aliyun_acr",
            registry_url="crpi.example.com",
            username="user",
            password="secret",
        )
        image_repository = self.service.create_repository(registry.id, "personal_demos", "api")

        self.assertEqual(self.service.resolve_repository_full_name(image_repository.id), "crpi.example.com/personal_demos/api")
        self.assertEqual(self.service.find_repository_for_image("crpi.example.com/personal_demos/api:latest").id, image_repository.id)

    def test_sync_tags_uses_registry_client_and_persists_metadata(self) -> None:
        registry = self.service.create_registry("Aliyun", "aliyun_acr", "crpi.example.com")
        image_repository = self.service.create_repository(registry.id, "personal_demos", "api")

        tags = self.service.sync_tags(image_repository.id)

        self.assertEqual(len(tags), 1)
        self.assertEqual(tags[0].tag, "latest")
        self.assertEqual(self.service.list_tags(image_repository.id)[0].platform, "linux/amd64")
```

- [ ] **Step 2: Run service tests to verify failure**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_image_registries.ImageRegistryServiceTests -v
```

Expected: FAIL or ERROR because `ImageRegistryService` does not exist.

- [ ] **Step 3: Implement service**

Create `app/image_registries/services.py`:

```python
from __future__ import annotations

import uuid
from typing import Callable, Optional

from .domain import ImageRegistry, ImageRepository, ImageTag, parse_image_reference, utcnow
from .repositories import ImageRegistryRepository


class ImageRegistryService:
    def __init__(self, repository: ImageRegistryRepository, client_factory: Callable[[ImageRegistry], object]) -> None:
        self.repository = repository
        self.client_factory = client_factory

    def list_registries(self) -> list[ImageRegistry]:
        return self.repository.list_registries()

    def get_registry(self, registry_id: str) -> Optional[ImageRegistry]:
        return self.repository.get_registry(registry_id)

    def create_registry(self, name: str, registry_type: str, registry_url: str, username: str = "", password: str = "", auth_config: dict[str, str] | None = None) -> ImageRegistry:
        registry = ImageRegistry(
            id=str(uuid.uuid4()),
            name=self._required(name, "registry name is required"),
            registry_type=self._required(registry_type, "registry type is required"),
            registry_url=self._normalize_registry_url(registry_url),
            username=username.strip(),
            password=password,
            auth_config=dict(auth_config or {}),
        )
        return self.repository.save_registry(registry)

    def update_registry(self, registry_id: str, name: str, registry_type: str, registry_url: str, username: str = "", password: str = "", auth_config: dict[str, str] | None = None) -> ImageRegistry:
        registry = self.repository.get_registry(registry_id)
        if registry is None:
            raise KeyError("image registry not found")
        registry.name = self._required(name, "registry name is required")
        registry.registry_type = self._required(registry_type, "registry type is required")
        registry.registry_url = self._normalize_registry_url(registry_url)
        registry.username = username.strip()
        if password:
            registry.password = password
        registry.auth_config = dict(auth_config or {})
        registry.updated_at = utcnow()
        return self.repository.save_registry(registry)

    def delete_registry(self, registry_id: str) -> bool:
        return self.repository.delete_registry(registry_id)

    def list_namespaces(self, registry_id: str):
        self._require_registry(registry_id)
        return self.repository.list_namespaces(registry_id)

    def create_repository(self, registry_id: str, namespace: str, name: str) -> ImageRepository:
        self._require_registry(registry_id)
        return self.repository.save_repository(
            registry_id,
            self._required(namespace, "namespace is required"),
            self._required(name, "repository name is required"),
        )

    def list_repositories(self, registry_id: str | None = None) -> list[ImageRepository]:
        if registry_id is not None:
            self._require_registry(registry_id)
        return self.repository.list_repositories(registry_id)

    def get_repository(self, repository_id: str) -> Optional[ImageRepository]:
        return self.repository.get_repository(repository_id)

    def delete_repository(self, repository_id: str) -> bool:
        return self.repository.delete_repository(repository_id)

    def list_tags(self, repository_id: str) -> list[ImageTag]:
        self._require_repository(repository_id)
        return self.repository.list_tags(repository_id)

    def sync_tags(self, repository_id: str) -> list[ImageTag]:
        image_repository = self._require_repository(repository_id)
        registry = self._require_registry(image_repository.registry_id)
        client = self.client_factory(registry)
        metadata = client.list_tag_metadata(registry, image_repository)
        return self.repository.replace_tags(repository_id, metadata)

    def resolve_repository_full_name(self, repository_id: str) -> str:
        return self._require_repository(repository_id).full_name

    def find_repository_for_image(self, image: str) -> ImageRepository:
        reference = parse_image_reference(image)
        repository = self.repository.find_repository(reference.registry_url, reference.namespace, reference.repository)
        if repository is None:
            raise ValueError("image repository is not registered")
        return repository

    def _require_registry(self, registry_id: str) -> ImageRegistry:
        registry = self.repository.get_registry(registry_id)
        if registry is None:
            raise KeyError("image registry not found")
        return registry

    def _require_repository(self, repository_id: str) -> ImageRepository:
        image_repository = self.repository.get_repository(repository_id)
        if image_repository is None:
            raise KeyError("image repository not found")
        return image_repository

    def _normalize_registry_url(self, value: str) -> str:
        cleaned = self._required(value, "registry url is required")
        return cleaned.removeprefix("https://").removeprefix("http://").rstrip("/")

    def _required(self, value: str, message: str) -> str:
        cleaned = str(value or "").strip()
        if not cleaned:
            raise ValueError(message)
        return cleaned
```

- [ ] **Step 4: Export service**

Update `app/image_registries/__init__.py` to export `ImageRegistryService`.

- [ ] **Step 5: Run service tests**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_image_registries.ImageRegistryServiceTests -v
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add app/image_registries/services.py app/image_registries/__init__.py tests/test_image_registries.py
git commit -m "feat: add image registry service"
```

## Task 4: Aliyun ACR Client and Manifest Parsing

**Files:**
- Create: `app/image_registries/clients.py`
- Modify: `app/image_registries/__init__.py`
- Test: `tests/test_image_registries.py`

- [ ] **Step 1: Write failing client parser tests**

Append to `tests/test_image_registries.py`:

```python
from datetime import datetime, timezone

from app.image_registries.clients import DockerManifestInspector


class DockerManifestInspectorTests(unittest.TestCase):
    def test_extracts_single_arch_size_created_and_platform(self) -> None:
        inspector = DockerManifestInspector(
            fetch_manifest=lambda ref: {
                "mediaType": "application/vnd.docker.distribution.manifest.v2+json",
                "config": {"digest": "sha256:config"},
                "layers": [{"size": 100}, {"size": 200}],
            },
            fetch_blob=lambda digest: {"created": "2026-06-23T10:00:00Z"},
        )

        metadata = inspector.inspect("latest")

        self.assertEqual(metadata.tag, "latest")
        self.assertEqual(metadata.digest, "sha256:config")
        self.assertEqual(metadata.size_bytes, 300)
        self.assertEqual(metadata.created_at, datetime(2026, 6, 23, 10, 0, tzinfo=timezone.utc))
        self.assertEqual(metadata.platform, "-")

    def test_prefers_linux_amd64_from_manifest_list(self) -> None:
        manifests = {
            "latest": {
                "mediaType": "application/vnd.docker.distribution.manifest.list.v2+json",
                "manifests": [
                    {"digest": "sha256:arm", "platform": {"os": "linux", "architecture": "arm64"}},
                    {"digest": "sha256:amd", "platform": {"os": "linux", "architecture": "amd64"}},
                ],
            },
            "sha256:amd": {
                "mediaType": "application/vnd.docker.distribution.manifest.v2+json",
                "config": {"digest": "sha256:config"},
                "layers": [{"size": 4096}],
            },
        }
        inspector = DockerManifestInspector(
            fetch_manifest=lambda ref: manifests[ref],
            fetch_blob=lambda digest: {"created": "2026-06-23T10:00:00Z"},
        )

        metadata = inspector.inspect("latest")

        self.assertEqual(metadata.platform, "linux/amd64")
        self.assertEqual(metadata.size_bytes, 4096)
```

- [ ] **Step 2: Run parser tests to verify failure**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_image_registries.DockerManifestInspectorTests -v
```

Expected: FAIL or ERROR because `DockerManifestInspector` does not exist.

- [ ] **Step 3: Implement manifest inspector and client skeleton**

Create `app/image_registries/clients.py` with:

```python
from __future__ import annotations

import base64
import json
from datetime import datetime
from typing import Callable, Protocol
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .domain import ImageRegistry, ImageRepository, ImageTagMetadata


ACCEPT_MANIFESTS = ", ".join(
    [
        "application/vnd.docker.distribution.manifest.v2+json",
        "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
        "application/vnd.oci.image.index.v1+json",
    ]
)


class RegistryClient(Protocol):
    def list_tag_metadata(self, registry: ImageRegistry, repository: ImageRepository) -> list[ImageTagMetadata]: ...


class DockerManifestInspector:
    def __init__(self, fetch_manifest: Callable[[str], dict], fetch_blob: Callable[[str], dict]) -> None:
        self.fetch_manifest = fetch_manifest
        self.fetch_blob = fetch_blob

    def inspect(self, tag: str) -> ImageTagMetadata:
        manifest = self.fetch_manifest(tag)
        platform = "-"
        if self._is_index(manifest):
            selected = self._select_manifest(manifest)
            if selected is None:
                return ImageTagMetadata(tag=tag, platform="-")
            platform_data = selected.get("platform") or {}
            platform = f"{platform_data.get('os')}/{platform_data.get('architecture')}"
            manifest = self.fetch_manifest(selected["digest"])
        config_digest = (manifest.get("config") or {}).get("digest") or ""
        size_bytes = sum(int(layer.get("size") or 0) for layer in manifest.get("layers") or [])
        created_at = None
        if config_digest:
            config = self.fetch_blob(config_digest)
            created = config.get("created")
            if created:
                created_at = datetime.fromisoformat(created.replace("Z", "+00:00"))
        return ImageTagMetadata(
            tag=tag,
            digest=config_digest,
            size_bytes=size_bytes,
            created_at=created_at,
            platform=platform,
        )

    def _is_index(self, manifest: dict) -> bool:
        media_type = manifest.get("mediaType") or ""
        return "manifest.list" in media_type or "image.index" in media_type

    def _select_manifest(self, manifest: dict) -> dict | None:
        candidates = [
            item
            for item in manifest.get("manifests") or []
            if (item.get("platform") or {}).get("os") != "unknown"
            and (item.get("platform") or {}).get("architecture") != "unknown"
        ]
        for os_name, arch in [("linux", "amd64"), ("linux", "arm64")]:
            for item in candidates:
                platform = item.get("platform") or {}
                if platform.get("os") == os_name and platform.get("architecture") == arch:
                    return item
        return candidates[0] if candidates else None
```

Then add `AliyunAcrRegistryClient` using `urllib.request`:

```python
class AliyunAcrRegistryClient:
    def list_tag_metadata(self, registry: ImageRegistry, repository: ImageRepository) -> list[ImageTagMetadata]:
        token = self._fetch_token(registry, repository)
        tags = self._get_json(f"https://{registry.registry_url}/v2/{repository.namespace}/{repository.name}/tags/list", token).get("tags") or []
        inspector = DockerManifestInspector(
            fetch_manifest=lambda ref: self._get_json(
                f"https://{registry.registry_url}/v2/{repository.namespace}/{repository.name}/manifests/{ref}",
                token,
                accept=ACCEPT_MANIFESTS,
            ),
            fetch_blob=lambda digest: self._get_json(
                f"https://{registry.registry_url}/v2/{repository.namespace}/{repository.name}/blobs/{digest}",
                token,
            ),
        )
        return [inspector.inspect(str(tag)) for tag in tags]
```

Implement `_fetch_token`, `_get_json`, and `create_registry_client`. For Aliyun defaults, derive region from `.cn-beijing.` in the registry URL and use `registry.aliyuncs.com:<region>:26842` unless `auth_config["service"]` overrides it; use `auth_config["realm"]` or `https://dockerauth.cn-hangzhou.aliyuncs.com/auth`.

- [ ] **Step 4: Run parser tests**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_image_registries.DockerManifestInspectorTests -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/image_registries/clients.py app/image_registries/__init__.py tests/test_image_registries.py
git commit -m "feat: inspect registry image tags"
```

## Task 5: Services Must Use Registered Repositories

**Files:**
- Modify: `app/db/schema.py`
- Modify: `app/deployments/domain.py`
- Modify: `app/deployments/repositories.py`
- Modify: `app/deployments/services.py`
- Modify: `app/deployments/wiring.py`
- Test: `tests/test_deployments.py`

- [ ] **Step 1: Write failing deployment service tests**

Update `tests/test_deployments.py` setup to create a `PostgresImageRegistryRepository` and `ImageRegistryService`. Add a helper:

```python
def create_image_repository(self) -> str:
    registry = self.image_registry_service.create_registry("Aliyun", "aliyun_acr", "registry.example.com")
    repository = self.image_registry_service.create_repository(registry.id, "billing", "api")
    return repository.id
```

Update service creation tests to pass `image_repository_id=self.create_image_repository()` and assert:

```python
self.assertEqual(reloaded.image_repository_id, image_repository_id)
self.assertEqual(reloaded.image_repository, "registry.example.com/billing/api")
```

Add:

```python
async def test_service_requires_registered_image_repository(self) -> None:
    project = self.project_service.create_project("Billing")

    with self.assertRaisesRegex(ValueError, "image repository not found"):
        self.service_service.create_service(
            project.id,
            name="api",
            default_agent_id="agent-1",
            container_name="billing-api",
            image_repository_id="missing",
        )
```

- [ ] **Step 2: Run targeted tests to verify failure**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_deployments.DeploymentServiceTests.test_service_requires_registered_image_repository -v
```

Expected: FAIL because `ServiceService` still accepts free-form `image_repository`.

- [ ] **Step 3: Change service domain and schema**

In `app/db/schema.py`, replace:

```python
Column("image_repository", String(500), nullable=False),
```

with:

```python
Column("image_repository_id", String(64), ForeignKey("image_repositories.id"), nullable=False),
```

In `app/deployments/domain.py`, change `DockerService` fields:

```python
image_repository_id: str
image_repository: str = ""
```

- [ ] **Step 4: Update deployment repository mapping**

In `app/deployments/repositories.py`, save `image_repository_id` and load it. `_service` returns:

```python
image_repository_id=row["image_repository_id"],
image_repository="",
```

The display value will be filled by service layer.

- [ ] **Step 5: Inject image registry service**

Update `ServiceService`, `DeploymentService`, and `ImageBuildService` constructors to accept `image_registry_service`. Add helper in `ServiceService`:

```python
def _attach_image_repository(self, service: DockerService) -> DockerService:
    service.image_repository = self.image_registry_service.resolve_repository_full_name(service.image_repository_id)
    return service
```

Use it in `list_services`, `get_service`, `create_service`, and `update_service`.

Validate:

```python
if not service.image_repository_id:
    raise ValueError("image repository is required")
self.image_registry_service.resolve_repository_full_name(service.image_repository_id)
```

- [ ] **Step 6: Resolve images in deployment/build services**

Replace `f"{service.image_repository}:{clean_tag}"` with:

```python
image_repository = self.image_registry_service.resolve_repository_full_name(service.image_repository_id)
resolved_image = f"{image_repository}:{clean_tag}"
```

- [ ] **Step 7: Update wiring**

In `app/deployments/wiring.py`, import `image_registry_service` from `app.image_registries` and pass it into `ServiceService`, `DeploymentService`, and `ImageBuildService`.

- [ ] **Step 8: Run deployment tests**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_deployments -v
```

Expected: PASS after updating existing fixtures from `image_repository=` to `image_repository_id=`.

- [ ] **Step 9: Commit**

```bash
git add app/db/schema.py app/deployments/domain.py app/deployments/repositories.py app/deployments/services.py app/deployments/wiring.py tests/test_deployments.py
git commit -m "feat: require registered image repositories for services"
```

## Task 6: Compose Import Enforces Registered Repository

**Files:**
- Modify: `app/deployments/services.py`
- Modify: `app/api/routes.py`
- Test: `tests/test_deployments.py`

- [ ] **Step 1: Write failing compose import tests**

In `tests/test_deployments.py`, update compose tests:

```python
async def test_parse_compose_resolves_registered_image_repository(self) -> None:
    image_repository_id = self.create_image_repository()
    payload = parse_compose_service_config(
        """
services:
  api:
    image: registry.example.com/billing/api:latest
    container_name: billing-api
""",
        self.image_registry_service,
    )

    self.assertEqual(payload["image_repository_id"], image_repository_id)

async def test_parse_compose_rejects_unregistered_image_repository(self) -> None:
    with self.assertRaisesRegex(ValueError, "image repository is not registered"):
        parse_compose_service_config(
            """
services:
  api:
    image: registry.example.com/billing/api:latest
""",
            self.image_registry_service,
        )
```

- [ ] **Step 2: Run tests to verify failure**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_deployments.DeploymentServiceTests.test_parse_compose_rejects_unregistered_image_repository -v
```

Expected: FAIL because compose parsing still returns `image_repository`.

- [ ] **Step 3: Update parser signature and routes**

Change:

```python
def parse_compose_service_config(content: str) -> Dict[str, object]:
```

to:

```python
def parse_compose_service_config(content: str, image_registry_service) -> Dict[str, object]:
```

Replace returned `"image_repository"` with:

```python
"image_repository_id": image_registry_service.find_repository_for_image(image).id,
```

Update `app/api/routes.py` parse endpoint to call:

```python
parse_compose_service_config(body.content, image_registry_service)
```

- [ ] **Step 4: Run compose tests**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_deployments -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/deployments/services.py app/api/routes.py tests/test_deployments.py
git commit -m "feat: require registered repositories for compose import"
```

## Task 7: REST Schemas and Image Registry API

**Files:**
- Modify: `app/schemas/rest.py`
- Modify: `app/api/routes.py`
- Modify: `app/image_registries/__init__.py`
- Test: `tests/test_image_registries.py`

- [ ] **Step 1: Write failing API tests**

Append:

```python
from fastapi.testclient import TestClient

from app.main import app


class ImageRegistryApiTests(unittest.TestCase):
    def test_registry_repository_and_sync_api(self) -> None:
        client = TestClient(app)

        registry_response = client.post(
            "/api/image-registries",
            json={
                "name": "Aliyun",
                "registry_type": "aliyun_acr",
                "registry_url": "crpi.example.com",
                "username": "user",
                "password": "secret",
                "auth_config": {},
            },
        )
        self.assertEqual(registry_response.status_code, 200)
        registry = registry_response.json()
        self.assertNotIn("secret", str(registry))

        repository_response = client.post(
            "/api/image-repositories",
            json={"registry_id": registry["id"], "namespace": "personal_demos", "name": "api"},
        )
        self.assertEqual(repository_response.status_code, 200)
        self.assertEqual(repository_response.json()["full_name"], "crpi.example.com/personal_demos/api")
```

- [ ] **Step 2: Run API test to verify failure**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_image_registries.ImageRegistryApiTests -v
```

Expected: FAIL because endpoints do not exist.

- [ ] **Step 3: Add Pydantic schemas**

In `app/schemas/rest.py`, add:

```python
class ImageRegistryPayload(BaseModel):
    name: str = Field(..., max_length=120)
    registry_type: str = Field(default="aliyun_acr", max_length=60)
    registry_url: str = Field(..., max_length=500)
    username: str = Field(default="", max_length=300)
    password: str = Field(default="", max_length=1000)
    auth_config: dict[str, str] = Field(default_factory=dict)


class ImageRegistryView(BaseModel):
    id: str
    name: str
    registry_type: str
    registry_url: str
    username: str = ""
    has_password: bool = False
    auth_config: dict[str, str] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class ImageRegistriesResponse(BaseModel):
    items: List[ImageRegistryView] = Field(default_factory=list)


class ImageRepositoryPayload(BaseModel):
    registry_id: str = Field(..., max_length=64)
    namespace: str = Field(..., max_length=300)
    name: str = Field(..., max_length=300)


class ImageRepositoryView(BaseModel):
    id: str
    registry_id: str
    namespace_id: str
    namespace: str
    name: str
    registry_url: str
    full_name: str
    last_synced_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class ImageRepositoriesResponse(BaseModel):
    items: List[ImageRepositoryView] = Field(default_factory=list)


class ImageTagView(BaseModel):
    id: str
    repository_id: str
    tag: str
    digest: str = ""
    size_bytes: int = 0
    image_created_at: Optional[datetime] = None
    platform: str = "-"
    synced_at: datetime


class ImageTagsResponse(BaseModel):
    items: List[ImageTagView] = Field(default_factory=list)
```

Update `ServicePayload` to use:

```python
image_repository_id: str = Field(..., max_length=64)
```

and `ServiceView` to include:

```python
image_repository: str = ""
```

- [ ] **Step 4: Add route helpers and endpoints**

In `app/api/routes.py`, import `image_registry_service`, new schemas, and add view helpers:

```python
def _image_registry_view(registry) -> ImageRegistryView:
    return ImageRegistryView(
        id=registry.id,
        name=registry.name,
        registry_type=registry.registry_type,
        registry_url=registry.registry_url,
        username=registry.username,
        has_password=bool(registry.password),
        auth_config=registry.auth_config,
        created_at=registry.created_at,
        updated_at=registry.updated_at,
    )
```

Add all endpoints listed in the spec. For `sync-tags`, call:

```python
return ImageTagsResponse(items=[_image_tag_view(item) for item in image_registry_service.sync_tags(repository_id)])
```

- [ ] **Step 5: Run API tests**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_image_registries.ImageRegistryApiTests -v
```

Expected: PASS.

- [ ] **Step 6: Run backend suite**

Run:

```bash
conda run -n devops-control-plane python -m unittest discover tests -v
```

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add app/schemas/rest.py app/api/routes.py app/image_registries/__init__.py tests/test_image_registries.py
git commit -m "feat: expose image registry api"
```

## Task 8: Frontend API and Navigation

**Files:**
- Create: `frontend/src/api/imageRegistries.ts`
- Modify: `frontend/src/components/Sidebar.vue`
- Modify: `frontend/src/router/index.ts`
- Create: `frontend/src/views/ImageRegistryList.vue`

- [ ] **Step 1: Add frontend API client**

Create `frontend/src/api/imageRegistries.ts`:

```typescript
import http from './http'

export interface ImageRegistry {
  id: string
  name: string
  registry_type: string
  registry_url: string
  username: string
  has_password: boolean
  auth_config: Record<string, string>
  created_at: string
  updated_at: string
}

export interface ImageRegistryPayload {
  name: string
  registry_type: string
  registry_url: string
  username: string
  password: string
  auth_config: Record<string, string>
}

export interface ImageRepository {
  id: string
  registry_id: string
  namespace_id: string
  namespace: string
  name: string
  registry_url: string
  full_name: string
  last_synced_at?: string | null
  created_at: string
  updated_at: string
}

export interface ImageRepositoryPayload {
  registry_id: string
  namespace: string
  name: string
}

export interface ImageTag {
  id: string
  repository_id: string
  tag: string
  digest: string
  size_bytes: number
  image_created_at?: string | null
  platform: string
  synced_at: string
}

export async function fetchImageRegistries(): Promise<ImageRegistry[]> {
  const { data } = await http.get<{ items: ImageRegistry[] }>('/api/image-registries')
  return data?.items ?? []
}

export async function createImageRegistry(payload: ImageRegistryPayload): Promise<ImageRegistry> {
  const { data } = await http.post<ImageRegistry>('/api/image-registries', payload)
  return data
}

export async function updateImageRegistry(id: string, payload: ImageRegistryPayload): Promise<ImageRegistry> {
  const { data } = await http.put<ImageRegistry>(`/api/image-registries/${encodeURIComponent(id)}`, payload)
  return data
}

export async function deleteImageRegistry(id: string): Promise<void> {
  await http.delete(`/api/image-registries/${encodeURIComponent(id)}`)
}

export async function fetchImageRepositories(): Promise<ImageRepository[]> {
  const { data } = await http.get<{ items: ImageRepository[] }>('/api/image-repositories')
  return data?.items ?? []
}

export async function createImageRepository(payload: ImageRepositoryPayload): Promise<ImageRepository> {
  const { data } = await http.post<ImageRepository>('/api/image-repositories', payload)
  return data
}

export async function deleteImageRepository(id: string): Promise<void> {
  await http.delete(`/api/image-repositories/${encodeURIComponent(id)}`)
}

export async function fetchImageTags(repositoryId: string): Promise<ImageTag[]> {
  const { data } = await http.get<{ items: ImageTag[] }>(`/api/image-repositories/${encodeURIComponent(repositoryId)}/tags`)
  return data?.items ?? []
}

export async function syncImageTags(repositoryId: string): Promise<ImageTag[]> {
  const { data } = await http.post<{ items: ImageTag[] }>(`/api/image-repositories/${encodeURIComponent(repositoryId)}/sync-tags`)
  return data?.items ?? []
}
```

- [ ] **Step 2: Add route and sidebar item**

In `frontend/src/router/index.ts`, import and route:

```typescript
import ImageRegistryList from '@/views/ImageRegistryList.vue'
```

```typescript
{
  path: '/image-registries',
  name: 'image-registries',
  component: ImageRegistryList,
}
```

In `frontend/src/components/Sidebar.vue`, add:

```typescript
{ name: 'image-registries', label: '镜像仓库', path: '/image-registries' },
```

and active detection:

```typescript
if (path.startsWith('/image-registries')) return 'image-registries'
```

- [ ] **Step 3: Create management view**

Create `frontend/src/views/ImageRegistryList.vue` with a two-column operational view: registry/repository management on the left and tag table on the right. Use `ElTable`, `ElDialog`, `ElForm`, `ElInput`, `ElSelect`, `ElButton`, `ElMessage`, and `ElPopconfirm`. Required reactive state:

```typescript
const registries = ref<ImageRegistry[]>([])
const repositories = ref<ImageRepository[]>([])
const selectedRepositoryId = ref('')
const tags = ref<ImageTag[]>([])
const loading = ref(false)
const syncing = ref(false)
const registryDialogVisible = ref(false)
const repositoryDialogVisible = ref(false)
```

Required commands:

```typescript
async function loadAll() {
  loading.value = true
  try {
    registries.value = await fetchImageRegistries()
    repositories.value = await fetchImageRepositories()
    if (!selectedRepositoryId.value && repositories.value.length) selectedRepositoryId.value = repositories.value[0].id
    if (selectedRepositoryId.value) tags.value = await fetchImageTags(selectedRepositoryId.value)
  } finally {
    loading.value = false
  }
}
```

Format size with:

```typescript
function formatSize(bytes: number) {
  if (!bytes) return '-'
  return `${(bytes / 1024 / 1024).toFixed(2)}MB`
}
```

- [ ] **Step 4: Run frontend type/build check**

Run:

```bash
cd frontend
npm run build
```

Expected: Build succeeds.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/api/imageRegistries.ts frontend/src/components/Sidebar.vue frontend/src/router/index.ts frontend/src/views/ImageRegistryList.vue
git commit -m "feat: add image registry management page"
```

## Task 9: Service Forms Use Repository Select

**Files:**
- Modify: `frontend/src/api/deployments.ts`
- Modify: `frontend/src/features/services/config/model/serviceConfigForm.ts`
- Modify: `frontend/src/components/ServiceConfigDialog.vue`
- Modify: `frontend/src/components/service-config/BasicInfoSection.vue`
- Modify: service detail components displaying image repository as needed.

- [ ] **Step 1: Update frontend service types**

In `frontend/src/api/deployments.ts`, replace `image_repository` in `ServicePayload` with:

```typescript
image_repository_id: string
```

Keep `DockerService` with both:

```typescript
image_repository_id: string
image_repository: string
```

- [ ] **Step 2: Update form model**

In `serviceConfigForm.ts`, rename `imageRepository` to `imageRepositoryId`, map from `config?.image_repository_id`, and emit `image_repository_id`. Update validation message to:

```typescript
throw new Error('服务名称、Agent、容器名和镜像仓库不能为空')
```

where the checked field is `payload.image_repository_id`.

- [ ] **Step 3: Update service config dialog**

Import repository API:

```typescript
import { fetchImageRepositories, type ImageRepository } from '@/api/imageRegistries'
```

Add local state:

```typescript
const imageRepositories = ref<ImageRepository[]>([])
```

Load them when dialog opens:

```typescript
watch(
  () => props.visible,
  async (visible) => {
    if (visible) imageRepositories.value = await fetchImageRepositories()
  },
)
```

Replace the image input with:

```vue
<el-select v-model="form.imageRepositoryId" filterable placeholder="镜像仓库">
  <el-option
    v-for="repository in imageRepositories"
    :key="repository.id"
    :label="repository.full_name"
    :value="repository.id"
  />
</el-select>
```

- [ ] **Step 4: Update basic info section**

Change props form from `imageRepository` to `imageRepositoryId`, load repositories the same way or accept them as prop from parent, and replace edit input with the repository select.

- [ ] **Step 5: Run frontend build**

Run:

```bash
cd frontend
npm run build
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/api/deployments.ts frontend/src/features/services/config/model/serviceConfigForm.ts frontend/src/components/ServiceConfigDialog.vue frontend/src/components/service-config/BasicInfoSection.vue frontend/src/components/service-detail frontend/src/views
git commit -m "feat: select registered repositories for services"
```

## Task 10: Final Backend and Frontend Verification

**Files:**
- Modify only files required by failures discovered in verification.

- [ ] **Step 1: Run full backend tests**

Run:

```bash
conda run -n devops-control-plane python -m unittest discover tests -v
```

Expected: PASS.

- [ ] **Step 2: Run frontend build**

Run:

```bash
cd frontend
npm run build
```

Expected: PASS.

- [ ] **Step 3: Inspect working tree**

Run:

```bash
git status --short
```

Expected: Only intentional uncommitted changes remain, if any. Existing unrelated user changes should not be reverted.

- [ ] **Step 4: Commit verification fixes if any**

If verification required fixes:

```bash
git add <fixed-files>
git commit -m "fix: stabilize image registry management"
```

If no fixes were required, do not create an empty commit.

## Self-Review

- Spec coverage: the plan covers the new left navigation module, three-level registry model, provider-level credentials, registered-only service repository imports, Aliyun ACR tag metadata sync, backend API, frontend management UI, and verification.
- Placeholder scan: no unfinished implementation slots remain.
- Type consistency: backend uses `image_repository_id` as source of truth and `image_repository` as resolved display field; frontend mirrors that split.
