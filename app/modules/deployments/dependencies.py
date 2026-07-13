from dataclasses import dataclass

from fastapi import Request

from ..tasks.service import TaskService
from .service import DeploymentService


@dataclass(frozen=True)
class DeploymentDependencies:
    deployment_service: DeploymentService
    task_service: TaskService


def get_deployment_dependencies(request: Request) -> DeploymentDependencies:
    container = request.app.state.container
    return DeploymentDependencies(
        deployment_service=container.get(DeploymentService),
        task_service=container.get(TaskService),
    )
