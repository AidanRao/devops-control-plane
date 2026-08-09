from dataclasses import dataclass

from fastapi import Request

from ..workflows.service import WorkflowLauncher
from .service import DeploymentCreationService


@dataclass(frozen=True)
class DeploymentCreationDependencies:
    service: DeploymentCreationService
    workflow_launcher: WorkflowLauncher


def get_deployment_creation_dependencies(
    request: Request,
) -> DeploymentCreationDependencies:
    container = request.app.state.container
    return DeploymentCreationDependencies(
        service=container.get(DeploymentCreationService),
        workflow_launcher=container.get(WorkflowLauncher),
    )
