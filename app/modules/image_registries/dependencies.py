from dataclasses import dataclass

from fastapi import Request

from .service import ImageRegistryService


@dataclass(frozen=True)
class ImageRegistryDependencies:
    image_registry_service: ImageRegistryService


def get_image_registry_dependencies(request: Request) -> ImageRegistryDependencies:
    return ImageRegistryDependencies(
        image_registry_service=request.app.state.container.get(ImageRegistryService)
    )
