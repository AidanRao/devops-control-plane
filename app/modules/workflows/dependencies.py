from fastapi import Request

from .repository import PostgresWorkflowRepository
from .service import WorkflowLauncher


def get_workflow_repository(request: Request) -> PostgresWorkflowRepository:
    return request.app.state.container.get(PostgresWorkflowRepository)


def get_workflow_launcher(request: Request) -> WorkflowLauncher:
    return request.app.state.container.get(WorkflowLauncher)
