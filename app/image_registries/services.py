from __future__ import annotations

import uuid
from typing import Callable, Optional
from urllib.parse import urlparse

from .domain import (
    ImageNamespace,
    ImageRegistry,
    ImageRepository,
    ImageTag,
    ImageTagMetadata,
    parse_image_reference,
)
from .repositories import ImageRegistryRepository


class ImageRegistryService:
    def __init__(
        self,
        repository: ImageRegistryRepository,
        client_factory: Callable[[ImageRegistry], object],
    ) -> None:
        self.repository = repository
        self.client_factory = client_factory

    def list_registries(self) -> list[ImageRegistry]:
        return self.repository.list_registries()

    def get_registry(self, registry_id: str) -> Optional[ImageRegistry]:
        return self.repository.get_registry(registry_id)

    def create_registry(
        self,
        name: str,
        registry_type: str,
        registry_url: str,
        username: str = "",
        password: str = "",
        auth_config: dict[str, str] | None = None,
    ) -> ImageRegistry:
        registry = ImageRegistry(
            id=str(uuid.uuid4()),
            name=self._require_clean_string(name, "registry name is required"),
            registry_type=self._require_clean_string(registry_type, "registry type is required"),
            registry_url=self._normalize_registry_url(registry_url),
            username=str(username or "").strip(),
            password=str(password or ""),
            auth_config=dict(auth_config or {}),
        )
        return self.repository.save_registry(registry)

    def update_registry(
        self,
        registry_id: str,
        name: str,
        registry_type: str,
        registry_url: str,
        username: str = "",
        password: str = "",
        auth_config: dict[str, str] | None = None,
    ) -> ImageRegistry:
        registry = self.repository.get_registry(registry_id)
        if registry is None:
            raise KeyError("image registry not found")

        registry.name = self._require_clean_string(name, "registry name is required")
        registry.registry_type = self._require_clean_string(registry_type, "registry type is required")
        registry.registry_url = self._normalize_registry_url(registry_url)
        registry.username = str(username or "").strip()
        if password:
            registry.password = str(password)
        if auth_config is not None:
            registry.auth_config = dict(auth_config)
        return self.repository.save_registry(registry)

    def delete_registry(self, registry_id: str) -> bool:
        return self.repository.delete_registry(registry_id)

    def list_namespaces(self, registry_id: str) -> list[ImageNamespace]:
        self._require_registry(registry_id)
        return self.repository.list_namespaces(registry_id)

    def create_repository(self, registry_id: str, namespace: str, name: str) -> ImageRepository:
        self._require_registry(registry_id)
        clean_namespace = self._require_clean_string(namespace, "namespace is required")
        clean_name = self._require_clean_string(name, "repository name is required")
        return self.repository.save_repository(registry_id, clean_namespace, clean_name)

    def update_repository(
        self,
        repository_id: str,
        registry_id: str,
        namespace: str,
        name: str,
    ) -> ImageRepository:
        self._require_repository(repository_id)
        self._require_registry(registry_id)
        clean_namespace = self._require_clean_string(namespace, "namespace is required")
        clean_name = self._require_clean_string(name, "repository name is required")
        return self.repository.save_repository(
            registry_id,
            clean_namespace,
            clean_name,
            repository_id=repository_id,
        )

    def list_repositories(self, registry_id: str | None = None) -> list[ImageRepository]:
        if registry_id is not None:
            self._require_registry(registry_id)
        return self.repository.list_repositories(registry_id)

    def get_repository(self, repository_id: str) -> ImageRepository:
        return self._require_repository(repository_id)

    def delete_repository(self, repository_id: str) -> bool:
        self._require_repository(repository_id)
        return self.repository.delete_repository(repository_id)

    def list_tags(self, repository_id: str) -> list[ImageTag]:
        self._require_repository(repository_id)
        return self.repository.list_tags(repository_id)

    def sync_tags(self, repository_id: str) -> list[ImageTag]:
        image_repository = self._require_repository(repository_id)
        registry = self._require_registry(image_repository.registry_id)
        client = self.client_factory(registry)
        tag_metadata = client.list_tag_metadata(registry, image_repository)
        return self.repository.replace_tags(image_repository.id, list(tag_metadata))

    def resolve_repository_full_name(self, repository_id: str) -> str:
        return self._require_repository(repository_id).full_name

    def find_repository_for_image(self, image_reference: str) -> ImageRepository:
        parsed = parse_image_reference(image_reference)
        image_repository = self.repository.find_repository(
            self._normalize_registry_url(parsed.registry_url),
            parsed.namespace,
            parsed.repository,
        )
        if image_repository is None:
            raise ValueError("image repository is not registered")
        return image_repository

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

    def _normalize_registry_url(self, registry_url: str) -> str:
        value = self._require_clean_string(registry_url, "registry url is required")
        if "?" in value or "#" in value:
            raise ValueError("registry url must be a host without path")
        if "://" in value:
            parsed = urlparse(value)
            if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
                raise ValueError("registry url must be a host without path")
            if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
                raise ValueError("registry url must be a host without path")
            return self._normalize_netloc(parsed.netloc)

        host = value.rstrip("/")
        if not host:
            raise ValueError("registry url is required")
        if "/" in host or "?" in host or "#" in host:
            raise ValueError("registry url must be a host without path")
        return self._normalize_netloc(host)

    def _normalize_netloc(self, netloc: str) -> str:
        parsed = urlparse(f"//{netloc}")
        try:
            parsed.port
        except ValueError as exc:
            raise ValueError("registry url must be a host without path") from exc
        if not parsed.hostname or parsed.username or parsed.password or "@" in netloc:
            raise ValueError("registry url must be a host without path")
        return parsed.netloc

    def _require_clean_string(self, value: str, message: str) -> str:
        clean_value = str(value or "").strip()
        if not clean_value:
            raise ValueError(message)
        return clean_value
