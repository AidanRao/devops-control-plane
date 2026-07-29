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
    api_client_id: str = ""
    api_client_secret: str = ""
    remark: str = ""
    is_healthy: bool = True
    last_checked_at: datetime = field(default_factory=utcnow)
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
    remark: str = ""
    is_healthy: bool = True
    last_checked_at: datetime = field(default_factory=utcnow)
    last_synced_at: Optional[datetime] = None
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)

    @property
    def full_name(self) -> str:
        return f"{self.registry_url}/{self.namespace}/{self.name}"


@dataclass
class ImagePlatformMetadata:
    digest: str = ""
    platform: str = "-"
    size_bytes: int = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


@dataclass
class ImageTag:
    id: str
    repository_id: str
    tag: str
    platforms: list[ImagePlatformMetadata] = field(default_factory=list)
    synced_at: datetime = field(default_factory=utcnow)


@dataclass
class ImageTagMetadata:
    tag: str
    platforms: list[ImagePlatformMetadata] = field(default_factory=list)


@dataclass(frozen=True)
class AssociatedService:
    id: str
    project_id: str
    project_name: str
    name: str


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


class ImageRegistryConflictError(ValueError):
    pass


class NamespaceNotEmptyError(ImageRegistryConflictError):
    pass


class RepositoryInUseError(ImageRegistryConflictError):
    def __init__(self, services: list[AssociatedService]) -> None:
        self.services = services
        names = ", ".join(item.name for item in services)
        super().__init__(f"image repository is used by service: {names}")


def parse_image_reference(value: str) -> ImageReference:
    cleaned = str(value or "").strip()
    without_digest = cleaned.split("@", 1)[0]
    slash_index = without_digest.rfind("/")
    tag_index = without_digest.rfind(":")
    without_tag = without_digest[:tag_index] if tag_index > slash_index else without_digest
    parts = without_tag.split("/")
    if len(parts) != 3 or any(not part for part in parts):
        raise ValueError("image reference must include registry, namespace, and repository")
    return ImageReference(registry_url=parts[0], namespace=parts[1], repository=parts[2])
