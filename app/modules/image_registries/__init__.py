from .domain import *

__all__ = ["ImageRegistryService", "ImageRegistrySyncScheduler"]


def __getattr__(name: str):
    # Keep package initialization domain-only so infrastructure adapters can
    # reference registry value objects without importing the service layer.
    if name == "ImageRegistryService":
        from .service import ImageRegistryService

        return ImageRegistryService
    if name == "ImageRegistrySyncScheduler":
        from .scheduler import ImageRegistrySyncScheduler

        return ImageRegistrySyncScheduler
    raise AttributeError(name)
