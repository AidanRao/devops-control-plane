from dataclasses import dataclass

from fastapi import Request

from .service import ProjectEnvironmentService, ProjectNetworkService, ProjectService
from .access import ProjectAccessService


@dataclass(frozen=True)
class ProjectDependencies:
    project_service: ProjectService
    project_environment_service: ProjectEnvironmentService
    project_network_service: ProjectNetworkService
    project_access_service: ProjectAccessService


def get_project_dependencies(request: Request) -> ProjectDependencies:
    container = request.app.state.container
    return ProjectDependencies(
        project_service=container.get(ProjectService),
        project_environment_service=container.get(ProjectEnvironmentService),
        project_network_service=container.get(ProjectNetworkService),
        project_access_service=container.get(ProjectAccessService),
    )
