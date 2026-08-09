from dataclasses import dataclass

from fastapi import Request

from ...infrastructure.github import GitHubAppClient
from ..workflows.service import WorkflowLauncher
from ..workflows.repository import PostgresWorkflowRepository
from .service import ImageBuildService


@dataclass(frozen=True)
class GitHubDependencies:
    github_app_client: GitHubAppClient


@dataclass(frozen=True)
class ImageBuildDependencies:
    image_build_service: ImageBuildService
    workflow_launcher: WorkflowLauncher
    workflow_repository: PostgresWorkflowRepository


def get_github_dependencies(request: Request) -> GitHubDependencies:
    return GitHubDependencies(
        github_app_client=request.app.state.container.get(GitHubAppClient)
    )


def get_image_build_dependencies(request: Request) -> ImageBuildDependencies:
    container = request.app.state.container
    return ImageBuildDependencies(
        image_build_service=container.get(ImageBuildService),
        workflow_launcher=container.get(WorkflowLauncher),
        workflow_repository=container.get(PostgresWorkflowRepository),
    )
