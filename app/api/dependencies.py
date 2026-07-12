from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import Request

from ..runtime.services import ContainerRuntimeService
from ..deployments.github_app import GitHubAppClient
from ..deployment_jobs.services import DeploymentService
from ..image_builds.services import ImageBuildService
from ..projects.services import ProjectEnvironmentService, ProjectNetworkService, ProjectService
from ..service_catalog.services import ServiceService
from ..image_registries.services import ImageRegistryService
from ..tasks.repository import PostgresTaskRepository
from ..tasks.service import TaskService


@dataclass(frozen=True)
class ApiDependencies:
    project_service: ProjectService
    project_environment_service: ProjectEnvironmentService
    project_network_service: ProjectNetworkService
    service_service: ServiceService
    deployment_service: DeploymentService
    image_build_service: ImageBuildService
    container_runtime_service: ContainerRuntimeService
    image_registry_service: ImageRegistryService
    github_app_client: GitHubAppClient
    task_repository: PostgresTaskRepository
    task_service: TaskService
    agent_registry: Any
    terminal_sessions: Any
    connection_manager: Any
    create_command: Any
    get_command_status: Any
    list_commands_for_agent: Any


def create_api_dependencies(container) -> ApiDependencies:
    from ..services.agent_registry import agent_registry
    from ..services.commands import create_command, get_command_status, list_commands_for_agent
    from ..services.terminal_sessions import terminal_sessions
    from ..ws.manager import manager

    return ApiDependencies(
        project_service=container.get(ProjectService),
        project_environment_service=container.get(ProjectEnvironmentService),
        project_network_service=container.get(ProjectNetworkService),
        service_service=container.get(ServiceService),
        deployment_service=container.get(DeploymentService),
        image_build_service=container.get(ImageBuildService),
        container_runtime_service=container.get(ContainerRuntimeService),
        image_registry_service=container.get(ImageRegistryService),
        github_app_client=container.get(GitHubAppClient),
        task_repository=container.get(PostgresTaskRepository),
        task_service=container.get(TaskService),
        agent_registry=agent_registry,
        terminal_sessions=terminal_sessions,
        connection_manager=manager,
        create_command=create_command,
        get_command_status=get_command_status,
        list_commands_for_agent=list_commands_for_agent,
    )


def get_api_dependencies(request: Request) -> ApiDependencies:
    return request.app.state.api_dependencies
