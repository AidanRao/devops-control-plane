from __future__ import annotations

from ...modules.image_registries.domain import ImageRegistry
from .aliyun import AliyunAcrRegistryClient
from .base import (
    RegistryAuthenticationError,
    RegistryClient,
    RegistryClientError,
    RegistryConnectionError,
    RegistryRepositoryNotFoundError,
    RegistryResponseError,
    UnsupportedRegistryOperationError,
)
from .docker import ACCEPT_MANIFESTS, DockerManifestInspector
from .tencent import TencentTcrPersonalRegistryClient


def create_registry_client(registry: ImageRegistry) -> RegistryClient:
    if registry.registry_type == "aliyun_acr":
        return AliyunAcrRegistryClient()
    if registry.registry_type == "tencent_tcr_personal":
        return TencentTcrPersonalRegistryClient()
    raise ValueError(f"unsupported registry type: {registry.registry_type}")


__all__ = [
    "ACCEPT_MANIFESTS",
    "AliyunAcrRegistryClient",
    "DockerManifestInspector",
    "RegistryAuthenticationError",
    "RegistryClient",
    "RegistryClientError",
    "RegistryConnectionError",
    "RegistryRepositoryNotFoundError",
    "RegistryResponseError",
    "TencentTcrPersonalRegistryClient",
    "UnsupportedRegistryOperationError",
    "create_registry_client",
]
