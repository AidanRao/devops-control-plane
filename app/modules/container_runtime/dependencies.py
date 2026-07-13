from dataclasses import dataclass

from fastapi import Request

from .service import ContainerRuntimeService


@dataclass(frozen=True)
class ContainerRuntimeDependencies:
    container_runtime_service: ContainerRuntimeService


def get_container_runtime_dependencies(request: Request) -> ContainerRuntimeDependencies:
    return ContainerRuntimeDependencies(
        container_runtime_service=request.app.state.container.get(ContainerRuntimeService)
    )
