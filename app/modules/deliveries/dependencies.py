from dataclasses import dataclass

from fastapi import Request

from ..workflows.service import WorkflowLauncher
from ..workflows.repository import PostgresWorkflowRepository
from .service import DeliveryService


@dataclass(frozen=True)
class DeliveryDependencies:
    delivery_service: DeliveryService
    workflow_launcher: WorkflowLauncher
    workflow_repository: PostgresWorkflowRepository


def get_delivery_dependencies(request: Request) -> DeliveryDependencies:
    return DeliveryDependencies(
        delivery_service=request.app.state.container.get(DeliveryService),
        workflow_launcher=request.app.state.container.get(WorkflowLauncher),
        workflow_repository=request.app.state.container.get(PostgresWorkflowRepository),
    )
