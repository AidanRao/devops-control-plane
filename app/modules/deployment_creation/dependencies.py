from dataclasses import dataclass

from fastapi import Request

from ..tasks.service import TaskService
from .service import DeploymentCreationService


@dataclass(frozen=True)
class DeploymentCreationDependencies:
    service: DeploymentCreationService
    task_service: TaskService


def get_deployment_creation_dependencies(
    request: Request,
) -> DeploymentCreationDependencies:
    container = request.app.state.container
    return DeploymentCreationDependencies(
        service=container.get(DeploymentCreationService),
        task_service=container.get(TaskService),
    )
