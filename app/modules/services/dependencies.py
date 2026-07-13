from dataclasses import dataclass

from fastapi import Request

from .service import ServiceService


@dataclass(frozen=True)
class ServiceDependencies:
    service_service: ServiceService


def get_service_dependencies(request: Request) -> ServiceDependencies:
    return ServiceDependencies(
        service_service=request.app.state.container.get(ServiceService)
    )
