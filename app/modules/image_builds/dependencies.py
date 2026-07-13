from dataclasses import dataclass

from fastapi import Request

from ...infrastructure.github import GitHubAppClient
from ..tasks.service import TaskService
from .service import ImageBuildService


@dataclass(frozen=True)
class GitHubDependencies:
    github_app_client: GitHubAppClient


@dataclass(frozen=True)
class ImageBuildDependencies:
    image_build_service: ImageBuildService
    task_service: TaskService


def get_github_dependencies(request: Request) -> GitHubDependencies:
    return GitHubDependencies(
        github_app_client=request.app.state.container.get(GitHubAppClient)
    )


def get_image_build_dependencies(request: Request) -> ImageBuildDependencies:
    container = request.app.state.container
    return ImageBuildDependencies(
        image_build_service=container.get(ImageBuildService),
        task_service=container.get(TaskService),
    )
