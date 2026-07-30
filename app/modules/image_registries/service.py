from __future__ import annotations

from dataclasses import dataclass
import uuid
from typing import Callable, Optional
from urllib.parse import urlparse

from ...infrastructure.registry import (
    RegistryAuthenticationError,
    RegistryClientError,
    RegistryRepositoryNotFoundError,
)
from .domain import (
    ImageCatalogNamespace,
    ImageCatalogRegistry,
    ImageNamespace,
    ImageRegistry,
    ImageRepository,
    ImageRepositoryDetail,
    ImageTag,
    NamespaceNotEmptyError,
    RepositoryInUseError,
    parse_image_reference,
    utcnow,
)
from .repository import ImageRegistryRepository


@dataclass(frozen=True)
class NamespaceRepositorySyncResult:
    repositories: list[ImageRepository]
    created_count: int
    existing_count: int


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
        auth_config: dict[str, str] | None = None,
    ) -> ImageRegistry:
        return self.repository.save_registry(
            ImageRegistry(
                id=str(uuid.uuid4()),
                name=self._require_clean_string(name, "registry name is required"),
                registry_type=self._require_clean_string(
                    registry_type,
                    "registry type is required",
                ),
                registry_url=self._normalize_registry_url(registry_url),
                auth_config=dict(auth_config or {}),
            )
        )

    def update_registry(
        self,
        registry_id: str,
        name: str,
        registry_type: str,
        registry_url: str,
        auth_config: dict[str, str] | None = None,
    ) -> ImageRegistry:
        registry = self._require_registry(registry_id)
        registry.name = self._require_clean_string(name, "registry name is required")
        registry.registry_type = self._require_clean_string(
            registry_type,
            "registry type is required",
        )
        registry.registry_url = self._normalize_registry_url(registry_url)
        if auth_config is not None:
            registry.auth_config = dict(auth_config)
        return self.repository.save_registry(registry)

    def list_namespaces(self, registry_id: str) -> list[ImageNamespace]:
        self._require_registry(registry_id)
        return self.repository.list_namespaces(registry_id)

    def get_namespace(self, namespace_id: str) -> ImageNamespace:
        return self._require_namespace(namespace_id)

    def create_namespace(
        self,
        registry_id: str,
        name: str,
        username: str = "",
        password: str = "",
        api_client_id: str = "",
        api_client_secret: str = "",
        remark: str = "",
    ) -> ImageNamespace:
        registry = self._require_registry(registry_id)
        checked_at = utcnow()
        candidate = ImageNamespace(
            id=str(uuid.uuid4()),
            registry_id=registry_id,
            name=self._require_clean_string(name, "namespace is required"),
            username=str(username or "").strip(),
            password=str(password or ""),
            api_client_id=str(api_client_id or "").strip(),
            api_client_secret=str(api_client_secret or ""),
            remark=self._clean_remark(remark),
            is_healthy=True,
            last_checked_at=checked_at,
        )
        self.client_factory(registry).check_namespace(registry, candidate)
        return self.repository.save_namespace(candidate)

    def update_namespace(
        self,
        namespace_id: str,
        registry_id: str,
        name: str,
        username: str = "",
        password: str = "",
        api_client_id: str = "",
        api_client_secret: str = "",
        remark: str = "",
    ) -> ImageNamespace:
        namespace = self._require_namespace(namespace_id)
        registry = self._require_registry(registry_id)
        candidate = ImageNamespace(
            id=namespace.id,
            registry_id=registry_id,
            name=self._require_clean_string(name, "namespace is required"),
            username=str(username or "").strip(),
            password=str(password) if password else namespace.password,
            api_client_id=str(api_client_id or "").strip(),
            api_client_secret=(
                str(api_client_secret) if api_client_secret else namespace.api_client_secret
            ),
            remark=self._clean_remark(remark),
            is_healthy=True,
            last_checked_at=utcnow(),
            created_at=namespace.created_at,
        )
        self.client_factory(registry).check_namespace(registry, candidate)
        namespace.registry_id = candidate.registry_id
        namespace.name = candidate.name
        namespace.username = candidate.username
        namespace.password = candidate.password
        namespace.api_client_id = candidate.api_client_id
        namespace.api_client_secret = candidate.api_client_secret
        namespace.remark = candidate.remark
        namespace.is_healthy = candidate.is_healthy
        namespace.last_checked_at = candidate.last_checked_at
        return self.repository.save_namespace(namespace)

    def count_repositories(self, namespace_id: str) -> int:
        self._require_namespace(namespace_id)
        return self.repository.count_repositories(namespace_id)

    def delete_namespace(self, namespace_id: str) -> bool:
        self._require_namespace(namespace_id)
        if self.repository.count_repositories(namespace_id):
            raise NamespaceNotEmptyError("image namespace contains repositories")
        return self.repository.delete_namespace(namespace_id)

    def create_repository(
        self,
        namespace_id: str,
        name: str,
        remark: str = "",
    ) -> ImageRepository:
        namespace = self._require_namespace(namespace_id)
        registry = self._require_registry(namespace.registry_id)
        checked_at = utcnow()
        candidate = ImageRepository(
            id=str(uuid.uuid4()),
            registry_id=registry.id,
            namespace_id=namespace.id,
            namespace=namespace.name,
            name=self._require_clean_string(name, "repository name is required"),
            registry_url=registry.registry_url,
            remark=self._clean_remark(remark),
            is_healthy=True,
            last_checked_at=checked_at,
        )
        self.client_factory(registry).check_repository(
            registry,
            namespace,
            candidate,
        )
        image_repository = self.repository.save_repository(
            namespace_id,
            candidate.name,
            repository_id=candidate.id,
            remark=candidate.remark,
            is_healthy=True,
            last_checked_at=checked_at,
        )
        self.sync_tags(image_repository.id)
        return self._require_repository(image_repository.id)

    def update_repository(
        self,
        repository_id: str,
        namespace_id: str,
        name: str,
        remark: str = "",
    ) -> ImageRepository:
        existing = self._require_repository(repository_id)
        if namespace_id != existing.namespace_id:
            raise ValueError("image repository namespace cannot be changed")
        namespace = self._require_namespace(existing.namespace_id)
        registry = self._require_registry(namespace.registry_id)
        checked_at = utcnow()
        candidate = ImageRepository(
            id=existing.id,
            registry_id=registry.id,
            namespace_id=namespace.id,
            namespace=namespace.name,
            name=self._require_clean_string(name, "repository name is required"),
            registry_url=registry.registry_url,
            remark=self._clean_remark(remark),
            is_healthy=True,
            last_checked_at=checked_at,
            last_synced_at=existing.last_synced_at,
            created_at=existing.created_at,
        )
        self.client_factory(registry).check_repository(
            registry,
            namespace,
            candidate,
        )
        return self.repository.save_repository(
            existing.namespace_id,
            candidate.name,
            repository_id=repository_id,
            remark=candidate.remark,
            is_healthy=True,
            last_checked_at=checked_at,
        )

    def list_repositories(self, registry_id: str | None = None) -> list[ImageRepository]:
        if registry_id is not None:
            self._require_registry(registry_id)
        return self.repository.list_repositories(registry_id)

    def get_repository(self, repository_id: str) -> ImageRepository:
        return self._require_repository(repository_id)

    def delete_repository(self, repository_id: str) -> bool:
        self._require_repository(repository_id)
        associated = self.repository.list_associated_services(repository_id)
        if associated:
            raise RepositoryInUseError(associated)
        return self.repository.delete_repository(repository_id)

    def remote_repository_exists(self, namespace_id: str, name: str) -> bool:
        namespace = self._require_namespace(namespace_id)
        registry = self._require_registry(namespace.registry_id)
        candidate = self._repository_candidate(namespace, registry, name)
        try:
            self.client_factory(registry).check_repository(
                registry,
                namespace,
                candidate,
            )
        except RegistryRepositoryNotFoundError:
            return False
        return True

    def create_remote_repository(self, namespace_id: str, name: str) -> None:
        namespace = self._require_namespace(namespace_id)
        registry = self._require_registry(namespace.registry_id)
        candidate = self._repository_candidate(namespace, registry, name)
        self.client_factory(registry).create_remote_repository(
            registry,
            namespace,
            candidate,
        )

    def delete_remote_repository(self, repository_id: str) -> None:
        image_repository = self._require_repository(repository_id)
        namespace = self._require_namespace(image_repository.namespace_id)
        registry = self._require_registry(namespace.registry_id)
        self.client_factory(registry).delete_remote_repository(
            registry,
            namespace,
            image_repository,
        )

    def sync_namespace_repositories(
        self,
        namespace_id: str,
    ) -> NamespaceRepositorySyncResult:
        namespace = self._require_namespace(namespace_id)
        registry = self._require_registry(namespace.registry_id)
        remote_names = [
            self._require_clean_string(name, "repository name is required")
            for name in self.client_factory(registry).list_remote_repositories(
                registry,
                namespace,
            )
        ]
        local_names = {
            repository.name
            for repository in self.repository.list_repositories(registry.id)
            if repository.namespace_id == namespace.id
        }
        checked_at = utcnow()
        created: list[ImageRepository] = []
        for name in remote_names:
            if name in local_names:
                continue
            image_repository = self.repository.save_repository(
                namespace.id,
                name,
                repository_id=str(uuid.uuid4()),
                is_healthy=True,
                last_checked_at=checked_at,
            )
            self.sync_tags(image_repository.id)
            created.append(self._require_repository(image_repository.id))
            local_names.add(name)
        return NamespaceRepositorySyncResult(
            repositories=created,
            created_count=len(created),
            existing_count=len(remote_names) - len(created),
        )

    def list_tags(self, repository_id: str) -> list[ImageTag]:
        self._require_repository(repository_id)
        return self.repository.list_tags(repository_id)

    def sync_tags(self, repository_id: str) -> list[ImageTag]:
        image_repository = self._require_repository(repository_id)
        namespace = self._require_namespace(image_repository.namespace_id)
        registry = self._require_registry(namespace.registry_id)
        client = self.client_factory(registry)
        checked_at = utcnow()
        try:
            tag_metadata = client.list_tag_metadata(
                registry,
                namespace,
                image_repository,
            )
        except RegistryAuthenticationError:
            self.repository.update_namespace_health(
                namespace.id,
                False,
                checked_at,
            )
            self.repository.update_repository_health(
                image_repository.id,
                False,
                checked_at,
            )
            raise
        except RegistryClientError:
            self.repository.update_repository_health(
                image_repository.id,
                False,
                checked_at,
            )
            raise
        tags = self.repository.replace_tags(
            image_repository.id,
            list(tag_metadata),
        )
        self.repository.update_namespace_health(namespace.id, True, checked_at)
        self.repository.update_repository_health(
            image_repository.id,
            True,
            checked_at,
        )
        return tags

    def get_catalog(self) -> list[ImageCatalogRegistry]:
        repositories = self.repository.list_repositories()
        repositories_by_namespace: dict[str, list[ImageRepository]] = {}
        for image_repository in repositories:
            repositories_by_namespace.setdefault(
                image_repository.namespace_id,
                [],
            ).append(image_repository)
        return [
            ImageCatalogRegistry(
                registry=registry,
                namespaces=[
                    ImageCatalogNamespace(
                        namespace=namespace,
                        repositories=repositories_by_namespace.get(namespace.id, []),
                    )
                    for namespace in self.repository.list_namespaces(registry.id)
                ],
            )
            for registry in self.repository.list_registries()
        ]

    def get_repository_detail(self, repository_id: str) -> ImageRepositoryDetail:
        image_repository = self._require_repository(repository_id)
        namespace = self._require_namespace(image_repository.namespace_id)
        return ImageRepositoryDetail(
            repository=image_repository,
            namespace=namespace,
            registry=self._require_registry(namespace.registry_id),
            services=self.repository.list_associated_services(repository_id),
        )

    def resolve_repository_full_name(self, repository_id: str) -> str:
        return self._require_repository(repository_id).full_name

    def resolve_tag_digest(self, repository_id: str, tag: str) -> str:
        clean_tag = self._require_clean_string(tag, "image tag is required")
        image_repository = self._require_repository(repository_id)
        namespace = self._require_namespace(image_repository.namespace_id)
        registry = self._require_registry(namespace.registry_id)
        digest = str(
            self.client_factory(registry).resolve_tag_digest(
                registry,
                namespace,
                image_repository,
                clean_tag,
            )
            or ""
        ).strip()
        if not digest.startswith("sha256:") or len(digest) <= len("sha256:"):
            raise RegistryClientError(
                f"image tag {clean_tag} returned an invalid digest"
            )
        return digest

    def resolve_repository_runtime_auth(self, repository_id: str) -> dict[str, str] | None:
        image_repository = self._require_repository(repository_id)
        namespace = self._require_namespace(image_repository.namespace_id)
        if not namespace.username or not namespace.password:
            return None
        registry = self._require_registry(namespace.registry_id)
        return {
            "registryUrl": registry.registry_url,
            "username": namespace.username,
            "password": namespace.password,
        }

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

    def _repository_candidate(
        self,
        namespace: ImageNamespace,
        registry: ImageRegistry,
        name: str,
    ) -> ImageRepository:
        return ImageRepository(
            id=str(uuid.uuid4()),
            registry_id=registry.id,
            namespace_id=namespace.id,
            namespace=namespace.name,
            name=self._require_clean_string(name, "repository name is required"),
            registry_url=registry.registry_url,
        )

    def _require_registry(self, registry_id: str) -> ImageRegistry:
        registry = self.repository.get_registry(registry_id)
        if registry is None:
            raise KeyError("image registry not found")
        return registry

    def _require_namespace(self, namespace_id: str) -> ImageNamespace:
        namespace = self.repository.get_namespace(namespace_id)
        if namespace is None:
            raise KeyError("image namespace not found")
        return namespace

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
        if not host or "/" in host or "?" in host or "#" in host:
            raise ValueError("registry url must be a host without path")
        return self._normalize_netloc(host)

    @staticmethod
    def _normalize_netloc(netloc: str) -> str:
        parsed = urlparse(f"//{netloc}")
        try:
            parsed.port
        except ValueError as exc:
            raise ValueError("registry url must be a host without path") from exc
        if not parsed.hostname or parsed.username or parsed.password or "@" in netloc:
            raise ValueError("registry url must be a host without path")
        return parsed.netloc

    @staticmethod
    def _require_clean_string(value: str, message: str) -> str:
        clean_value = str(value or "").strip()
        if not clean_value:
            raise ValueError(message)
        return clean_value

    @staticmethod
    def _clean_remark(value: str) -> str:
        clean_value = str(value or "").strip()
        if len(clean_value) > 100:
            raise ValueError("remark must not exceed 100 characters")
        return clean_value
