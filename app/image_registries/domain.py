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
class ImagePlatformMetadata:
    digest: str = ""
    platform: str = "-"
    size_bytes: int = 0
    created_at: Optional[datetime] = None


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
