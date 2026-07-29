from dataclasses import dataclass

from fastapi import Request

from ..tasks.service import TaskService
from .service import DeliveryService


@dataclass(frozen=True)
class DeliveryDependencies:
    delivery_service: DeliveryService
    task_service: TaskService


def get_delivery_dependencies(request: Request) -> DeliveryDependencies:
    return DeliveryDependencies(
        delivery_service=request.app.state.container.get(DeliveryService),
        task_service=request.app.state.container.get(TaskService),
    )
