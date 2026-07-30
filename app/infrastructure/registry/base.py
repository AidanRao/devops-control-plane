from __future__ import annotations

from typing import Protocol

from ...modules.image_registries.domain import ImageNamespace, ImageRegistry, ImageRepository, ImageTagMetadata


class RegistryClientError(Exception):
    pass


class RegistryAuthenticationError(RegistryClientError):
    pass


class RegistryConnectionError(RegistryClientError):
    pass


class RegistryResponseError(RegistryClientError):
    pass


class RegistryRepositoryNotFoundError(RegistryResponseError):
    pass


class UnsupportedRegistryOperationError(RegistryClientError):
    pass


class RegistryClient(Protocol):
    def check_namespace(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
    ) -> None: ...

    def check_repository(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> None: ...

    def list_tag_metadata(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> list[ImageTagMetadata]: ...

    def resolve_tag_digest(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
        tag: str,
    ) -> str: ...

    def create_remote_repository(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> None: ...

    def delete_remote_repository(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> None: ...

    def list_remote_repositories(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
    ) -> list[str]: ...
