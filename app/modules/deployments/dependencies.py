from dataclasses import dataclass

from fastapi import Request

from .service import DeploymentService
from ..workflows.repository import PostgresWorkflowRepository


@dataclass(frozen=True)
class DeploymentDependencies:
    deployment_service: DeploymentService
    workflow_repository: PostgresWorkflowRepository


def get_deployment_dependencies(request: Request) -> DeploymentDependencies:
    container = request.app.state.container
    return DeploymentDependencies(
        deployment_service=container.get(DeploymentService),
        workflow_repository=container.get(PostgresWorkflowRepository),
    )
