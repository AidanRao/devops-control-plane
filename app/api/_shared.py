from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import HTMLResponse
import hashlib
import hmac
import json
import secrets
import time
from urllib.parse import quote

from ..config import settings

from ..schemas.rest import (
    AgentCommandHistoryResponse,
    AgentsResponse,
    AgentInfo,
    BuildPrecheckRequest,
    BuildPrecheckView,
    ContainerActionResponse,
    ContainerImageBuildMetadataView,
    ContainerLogsView,
    ContainerResourceHistoryPointView,
    ContainerResourceHistoryView,
    ContainerResourceUsageView,
    ContainerStatusView,
    ContainerPortView,
    CommandStatusResponse,
    ComposeServiceConfigRequest,
    CreateDeploymentRequest,
    CreateImageBuildRequest,
    CreateTaskResponse,
    CreateTerminalSessionRequest,
    CreateTerminalSessionResponse,
    CreateCommandRequest,
    CreateCommandResponse,
    DeleteTerminalSessionResponse,
    DeploymentView,
    DeploymentsResponse,
    ImageBuildBranchesResponse,
    ImageBuildView,
    ImageBuildsResponse,
    ImageRegistriesResponse,
    ImageRegistryCatalogResponse,
    ImageCatalogRegistryView,
    ImageCatalogNamespaceView,
    ImageRegistryPayload,
    ImageRegistryView,
    ImageNamespacePayload,
    ImageNamespaceView,
    NamespaceRepositorySyncResponse,
    RemoteRepositoryCheckResponse,
    ImageRepositoriesResponse,
    ImageRepositoryDetailView,
    ImageRepositoryPayload,
    ImageRepositoryView,
    AssociatedServiceView,
    ImagePlatformView,
    ImageTagsResponse,
    ImageTagView,
    ListTerminalSessionsResponse,
    ProjectEnvironmentPayload,
    ProjectEnvironmentView,
    ProjectEnvironmentsResponse,
    ProjectNetworkPayload,
    ProjectNetworkView,
    ProjectNetworksResponse,
    ProjectPayload,
    ProjectsResponse,
    ProjectView,
    ServicePayload,
    ServiceEnvironmentPayload,
    ServiceEnvironmentView,
    ServicesResponse,
    ServiceView,
    TerminalSessionSnapshot,
    UpdateAgentRemarkRequest,
    UpdateAgentRemarkResponse,
    UpdateTerminalSessionRequest,
)
from ..service_catalog.services import parse_compose_service_config
from ..image_registries import (
    NamespaceNotEmptyError,
    RepositoryInUseError,
    RegistryAuthenticationError,
    RegistryClientError,
    RegistryConnectionError,
    RegistryRepositoryNotFoundError,
    UnsupportedRegistryOperationError,
)
from ..schemas.ws import CommandPushPayload, TerminalSessionClosePayload, TerminalSessionOpenPayload

import uuid


def _project_view(project) -> ProjectView:
    return ProjectView(
        id=project.id,
        name=project.name,
        slug=project.slug,
        description=project.description,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


def _project_environment_view(environment) -> ProjectEnvironmentView:
    return ProjectEnvironmentView(
        id=environment.id,
        project_id=environment.project_id,
        name=environment.name,
        is_default=environment.is_default,
        created_at=environment.created_at,
        updated_at=environment.updated_at,
    )


def _project_network_view(network) -> ProjectNetworkView:
    return ProjectNetworkView(
        id=network.id,
        project_id=network.project_id,
        environment_name=network.environment_name,
        name=network.name,
        docker_name=network.docker_name,
        driver=network.driver,
        created_at=network.created_at,
        updated_at=network.updated_at,
    )


def _service_environment_view(environment) -> ServiceEnvironmentView:
    return ServiceEnvironmentView(
        id=environment.id,
        project_id=environment.project_id,
        service_id=environment.service_id,
        environment_name=environment.environment_name,
        agent_id=environment.agent_id,
        container_base_name=environment.container_base_name,
        container_name=environment.container_name,
        remark=environment.remark,
        ports=environment.ports,
        env=environment.env,
        volumes=environment.volumes,
        network_ids=environment.network_ids,
        networks=[_project_network_view(network) for network in environment.networks],
        memory_limit_mb=environment.memory_limit_mb,
        cpu_limit=environment.cpu_limit,
        restart_policy=environment.restart_policy,
        enabled=environment.enabled,
        created_at=environment.created_at,
        updated_at=environment.updated_at,
    )


def _service_view(service) -> ServiceView:
    return ServiceView(
        id=service.id,
        project_id=service.project_id,
        name=service.name,
        default_agent_id=service.default_agent_id,
        container_name=service.container_name,
        image_repository_id=service.image_repository_id,
        image_repository=service.image_repository,
        build_enabled=service.build_enabled,
        build_agent_id=service.build_agent_id,
        github_installation_id=service.github_installation_id,
        github_repository_id=service.github_repository_id,
        github_repository_full_name=service.github_repository_full_name,
        default_git_branch=service.default_git_branch,
        dockerfile_path=service.dockerfile_path,
        build_context_dir=service.build_context_dir,
        multi_platform_build_enabled=service.multi_platform_build_enabled,
        build_platforms=service.build_platforms,
        build_timeout_minutes=service.build_timeout_minutes,
        ports=service.ports,
        env=service.env,
        volumes=service.volumes,
        network_ids=service.network_ids,
        networks=[_project_network_view(network) for network in service.networks],
        memory_limit_mb=service.memory_limit_mb,
        cpu_limit=service.cpu_limit,
        restart_policy=service.restart_policy,
        default_environment_name=service.default_environment_name,
        project_environments=[
            _project_environment_view(environment)
            for environment in service.project_environments
        ],
        environments=[
            _service_environment_view(environment)
            for environment in service.environments
        ],
        health_check_port=service.health_check_port,
        health_check_path=service.health_check_path,
        health_check_timeout_seconds=service.health_check_timeout_seconds,
        health_check_interval_seconds=service.health_check_interval_seconds,
        health_check_retries=service.health_check_retries,
        environment_configs=[
            {
                "environment_name": environment.environment_name,
                "enabled": environment.enabled,
                "agent_id": environment.agent_id if environment.enabled else "",
            }
            for environment in service.environments
        ],
        created_at=service.created_at,
        updated_at=service.updated_at,
    )


def _image_registry_view(registry) -> ImageRegistryView:
    return ImageRegistryView(
        id=registry.id,
        name=registry.name,
        registry_type=registry.registry_type,
        registry_url=registry.registry_url,
        auth_config=registry.auth_config,
        created_at=registry.created_at,
        updated_at=registry.updated_at,
    )


def _namespace_health_status(namespace, registry=None, repositories=None) -> str:
    if registry and registry.registry_type == "aliyun_acr":
        return (
            "ok"
            if namespace.is_healthy
            and any(repository.last_synced_at for repository in repositories or [])
            else "unknown"
        )
    return "ok" if namespace.is_healthy else "error"


def _repository_health_status(repository, registry=None) -> str:
    if registry and registry.registry_type == "aliyun_acr":
        return "ok" if repository.is_healthy and repository.last_synced_at else "unknown"
    return "ok" if repository.is_healthy else "error"


def _image_namespace_view(
    namespace,
    repository_count: int = 0,
    registry=None,
    repositories=None,
) -> ImageNamespaceView:
    return ImageNamespaceView(
        id=namespace.id,
        registry_id=namespace.registry_id,
        name=namespace.name,
        username=namespace.username,
        has_password=bool(namespace.password),
        api_client_id=namespace.api_client_id,
        has_api_client_secret=bool(namespace.api_client_secret),
        is_healthy=namespace.is_healthy,
        health_status=_namespace_health_status(namespace, registry, repositories),
        last_checked_at=namespace.last_checked_at,
        repository_count=repository_count,
        created_at=namespace.created_at,
        updated_at=namespace.updated_at,
    )


def _image_repository_view(repository, registry=None) -> ImageRepositoryView:
    return ImageRepositoryView(
        id=repository.id,
        registry_id=repository.registry_id,
        namespace_id=repository.namespace_id,
        namespace=repository.namespace,
        name=repository.name,
        registry_url=repository.registry_url,
        full_name=repository.full_name,
        is_healthy=repository.is_healthy,
        health_status=_repository_health_status(repository, registry),
        last_checked_at=repository.last_checked_at,
        last_synced_at=repository.last_synced_at,
        created_at=repository.created_at,
        updated_at=repository.updated_at,
    )


def _image_registry_catalog_response(catalog) -> ImageRegistryCatalogResponse:
    return ImageRegistryCatalogResponse(
        items=[
            ImageCatalogRegistryView(
                **_image_registry_view(item.registry).model_dump(),
                namespaces=[
                    ImageCatalogNamespaceView(
                        **_image_namespace_view(
                            namespace.namespace,
                            len(namespace.repositories),
                            item.registry,
                            namespace.repositories,
                        ).model_dump(),
                        repositories=[
                            _image_repository_view(repository, item.registry)
                            for repository in namespace.repositories
                        ],
                    )
                    for namespace in item.namespaces
                ],
            )
            for item in catalog
        ]
    )


def _image_repository_detail_view(
    detail,
    repository_count: int,
) -> ImageRepositoryDetailView:
    return ImageRepositoryDetailView(
        repository=_image_repository_view(detail.repository, detail.registry),
        namespace=_image_namespace_view(
            detail.namespace,
            repository_count=repository_count,
            registry=detail.registry,
            repositories=[detail.repository],
        ),
        registry=_image_registry_view(detail.registry),
        services=[
            AssociatedServiceView(
                id=item.id,
                project_id=item.project_id,
                project_name=item.project_name,
                name=item.name,
            )
            for item in detail.services
        ],
    )


def _image_tag_view(tag) -> ImageTagView:
    return ImageTagView(
        id=tag.id,
        repository_id=tag.repository_id,
        tag=tag.tag,
        platforms=[
            ImagePlatformView(
                digest=item.digest,
                platform=item.platform,
                size_bytes=item.size_bytes,
                created_at=item.created_at,
            )
            for item in tag.platforms
        ],
        synced_at=tag.synced_at,
    )


def _map_registry_client_error(exc: RegistryClientError) -> HTTPException:
    if isinstance(exc, RegistryAuthenticationError):
        return HTTPException(status_code=401, detail=str(exc))
    if isinstance(exc, RegistryConnectionError):
        return HTTPException(status_code=502, detail=str(exc))
    if isinstance(exc, RegistryRepositoryNotFoundError):
        return HTTPException(status_code=422, detail=str(exc))
    if isinstance(exc, UnsupportedRegistryOperationError):
        return HTTPException(status_code=422, detail=str(exc))
    return HTTPException(status_code=502, detail=str(exc))


def _deployment_view(deployment) -> DeploymentView:
    return DeploymentView(
        id=deployment.id,
        project_id=deployment.project_id,
        service_id=deployment.service_id,
        environment_name=deployment.environment_name,
        target_agent_id=deployment.target_agent_id,
        container_name=deployment.container_name,
        image_tag=deployment.image_tag,
        resolved_image=deployment.resolved_image,
        status=deployment.status,
        steps=[
            {
                "id": step.id,
                "deployment_id": step.deployment_id,
                "name": step.name,
                "status": step.status,
                "command": step.command,
                "stdout": step.stdout,
                "stderr": step.stderr,
                "operation_id": step.operation_id,
                "operation_type": step.operation_type,
                "operation_spec": step.operation_spec,
                "result_code": step.result_code,
                "result_message": step.result_message,
                "result_details": step.result_details,
                "started_at": step.started_at,
                "finished_at": step.finished_at,
                "exit_code": step.exit_code,
            }
            for step in deployment.steps
        ],
        created_at=deployment.created_at,
        updated_at=deployment.updated_at,
        started_at=deployment.started_at,
        finished_at=deployment.finished_at,
    )


def _image_build_view(build) -> ImageBuildView:
    return ImageBuildView(
        id=build.id,
        project_id=build.project_id,
        service_id=build.service_id,
        agent_id=build.agent_id,
        git_repository=build.git_repository,
        git_branch=build.git_branch,
        build_context_dir=build.build_context_dir,
        image_tag=build.image_tag,
        resolved_image=build.resolved_image,
        multi_platform_build_enabled=build.multi_platform_build_enabled,
        build_platforms=build.build_platforms,
        build_timeout_minutes=build.build_timeout_minutes,
        build_number=build.build_number,
        commit_sha=build.commit_sha,
        trigger_type=build.trigger_type,
        trigger_ref=build.trigger_ref,
        trigger_payload=build.trigger_payload,
        status=build.status,
        steps=[
            {
                "id": step.id,
                "build_id": step.build_id,
                "name": step.name,
                "status": step.status,
                "command": step.command,
                "stdout": step.stdout,
                "stderr": step.stderr,
                "started_at": step.started_at,
                "finished_at": step.finished_at,
                "exit_code": step.exit_code,
            }
            for step in build.steps
        ],
        created_at=build.created_at,
        updated_at=build.updated_at,
        started_at=build.started_at,
        finished_at=build.finished_at,
    )


def _container_status_view(status) -> ContainerStatusView:
    return ContainerStatusView(
        agent_id=status.agent_id,
        container_name=status.container_name,
        exists=status.exists,
        running=status.running,
        status=status.status,
        image=status.image,
        command=status.command,
        started_at=status.started_at,
        finished_at=status.finished_at,
        restart_count=status.restart_count,
        env=status.env,
        ports=[
            ContainerPortView(
                private_port=item.private_port,
                type=item.type,
                public_address=item.public_address,
                public_port=item.public_port,
            )
            for item in status.ports
        ],
        resources=(
            ContainerResourceUsageView(
                cpu_percent=status.resources.cpu_percent,
                cpu_limit=status.resources.cpu_limit,
                memory_usage=status.resources.memory_usage,
                memory_limit=status.resources.memory_limit,
                memory_percent=status.resources.memory_percent,
                disk_read_bytes=status.resources.disk_read_bytes,
                disk_write_bytes=status.resources.disk_write_bytes,
                network_rx_bytes=status.resources.network_rx_bytes,
                network_tx_bytes=status.resources.network_tx_bytes,
            )
            if status.resources
            else None
        ),
        image_build=(
            ContainerImageBuildMetadataView(
                git_branch=status.image_build.git_branch,
                commit_sha=status.image_build.commit_sha,
                commit_info=status.image_build.commit_info,
            )
            if status.image_build
            else None
        ),
    )


def _container_resource_history_view(history) -> ContainerResourceHistoryView:
    return ContainerResourceHistoryView(
        agent_id=history.agent_id,
        container_name=history.container_name,
        items=[
            ContainerResourceHistoryPointView(
                sampled_at=item.sampled_at,
                cpu_percent=item.cpu_percent,
                memory_usage=item.memory_usage,
                memory_limit=item.memory_limit,
                memory_percent=item.memory_percent,
                disk_read_bytes=item.disk_read_bytes,
                disk_write_bytes=item.disk_write_bytes,
                network_rx_bytes=item.network_rx_bytes,
                network_tx_bytes=item.network_tx_bytes,
            )
            for item in history.items
        ],
    )


def _container_logs_view(logs) -> ContainerLogsView:
    return ContainerLogsView(
        agent_id=logs.agent_id,
        container_name=logs.container_name,
        logs=logs.logs,
    )


def _container_action_response(result) -> ContainerActionResponse:
    return ContainerActionResponse(
        action=result.action,
        agent_id=result.agent_id,
        container_name=result.container_name,
        ok=result.ok,
        message=result.message,
    )


def _map_domain_error(exc: Exception) -> HTTPException:
    message = str(exc)
    if isinstance(exc, KeyError):
        return HTTPException(status_code=404, detail=message.strip("'"))
    if isinstance(exc, RepositoryInUseError):
        return HTTPException(
            status_code=409,
            detail={
                "message": message,
                "services": [
                    {
                        "id": item.id,
                        "project_id": item.project_id,
                        "project_name": item.project_name,
                        "name": item.name,
                    }
                    for item in exc.services
                ],
            },
        )
    if isinstance(exc, NamespaceNotEmptyError):
        return HTTPException(status_code=409, detail=message)
    if "already exists" in message or "is used by service" in message:
        return HTTPException(status_code=409, detail=message)
    if "already running" in message:
        return HTTPException(status_code=409, detail=message)
    if "offline" in message:
        return HTTPException(status_code=503, detail=message)
    return HTTPException(status_code=422, detail=message)
