from dataclasses import asdict

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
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
    BuildPrecheckGroupView,
    BuildPrecheckInputView,
    BuildPrecheckItemView,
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
from ..services.commands import (
    create_command,
    get_command_status,
    list_commands_for_agent,
)
from ..services.agent_registry import agent_registry
from ..deployments import (
    build_precheck_service,
    container_runtime_service,
    deployment_service,
    image_build_service,
    github_app_client,
    image_registry_service,
    project_network_service,
    project_environment_service,
    project_service,
    service_service,
)
from ..deployments.prechecks import BuildPrecheckInput
from ..deployments.services import parse_compose_service_config
from ..image_registries import (
    NamespaceNotEmptyError,
    RepositoryInUseError,
    RegistryAuthenticationError,
    RegistryClientError,
    RegistryConnectionError,
    RegistryRepositoryNotFoundError,
    UnsupportedRegistryOperationError,
)
from ..services.terminal_sessions import terminal_sessions
from ..ws.manager import manager
from ..schemas.ws import CommandPushPayload, TerminalSessionClosePayload, TerminalSessionOpenPayload

import uuid


router = APIRouter()


def _github_install_state() -> str:
    secret = settings.GITHUB_APP_WEBHOOK_SECRET or settings.SSO_SESSION_SECRET
    if not secret:
        raise HTTPException(status_code=503, detail="GitHub App state secret is not configured")
    value = f"{int(time.time())}.{secrets.token_urlsafe(18)}"
    signature = hmac.new(secret.encode(), value.encode(), hashlib.sha256).hexdigest()
    return f"{value}.{signature}"


def _verify_github_install_state(state: str) -> bool:
    secret = settings.GITHUB_APP_WEBHOOK_SECRET or settings.SSO_SESSION_SECRET
    value, separator, signature = state.rpartition(".")
    if not secret or not separator:
        return False
    expected = hmac.new(secret.encode(), value.encode(), hashlib.sha256).hexdigest()
    try:
        timestamp = int(value.split(".", 1)[0])
    except (TypeError, ValueError):
        return False
    return hmac.compare_digest(signature, expected) and abs(int(time.time()) - timestamp) <= 900


@router.get("/github/app/install-url")
async def github_app_install_url() -> dict:
    if not settings.GITHUB_APP_SLUG:
        raise HTTPException(status_code=503, detail="GITHUB_APP_SLUG is not configured")
    state = _github_install_state()
    return {
        "url": f"https://github.com/apps/{quote(settings.GITHUB_APP_SLUG)}/installations/new?state={quote(state)}"
    }


@router.get("/github/app/installations")
async def github_app_installations() -> dict:
    try:
        return {"items": github_app_client.list_installations()}
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/github/app/installations/{installation_id}/repositories")
async def github_app_repositories(installation_id: int) -> dict:
    try:
        return {"items": github_app_client.list_installation_repositories(installation_id)}
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/github/app/callback", response_class=HTMLResponse, include_in_schema=False)
async def github_app_callback(installation_id: int, state: str, setup_action: str = "install") -> HTMLResponse:
    if not _verify_github_install_state(state):
        raise HTTPException(status_code=400, detail="invalid or expired GitHub App installation state")
    message = json.dumps(
        {
            "type": "devops-control-plane:github-app-installed",
            "installationId": installation_id,
            "setupAction": setup_action,
        }
    ).replace("<", "\\u003c")
    return HTMLResponse(
        "<!doctype html><meta charset='utf-8'><title>GitHub App installed</title>"
        f"<script>if(window.opener){{window.opener.postMessage({message}, window.location.origin);window.close()}}</script>"
        "<p>GitHub App 安装完成，可以关闭此窗口。</p>"
    )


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


def _image_repository_detail_view(detail) -> ImageRepositoryDetailView:
    return ImageRepositoryDetailView(
        repository=_image_repository_view(detail.repository, detail.registry),
        namespace=_image_namespace_view(
            detail.namespace,
            repository_count=image_registry_service.count_repositories(
                detail.namespace.id
            ),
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


def _build_precheck_view(task) -> BuildPrecheckView:
    return BuildPrecheckView(
        id=task.id,
        status=task.status,
        input=BuildPrecheckInputView(**asdict(task.input)),
        groups=[
            BuildPrecheckGroupView(
                key=group.key,
                status=group.status,
                items=[
                    BuildPrecheckItemView(
                        key=item.key,
                        status=item.status,
                        message=item.message,
                    )
                    for item in group.items
                ],
            )
            for group in task.groups
        ],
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


@router.post("/service-build-prechecks", response_model=BuildPrecheckView)
async def create_service_build_precheck_endpoint(
    body: BuildPrecheckRequest,
    background_tasks: BackgroundTasks,
) -> BuildPrecheckView:
    try:
        task = build_precheck_service.start(BuildPrecheckInput(**body.model_dump()))
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    background_tasks.add_task(build_precheck_service.run, task.id)
    return _build_precheck_view(task)


@router.get("/service-build-prechecks/{precheck_id}", response_model=BuildPrecheckView)
async def get_service_build_precheck_endpoint(precheck_id: str) -> BuildPrecheckView:
    task = build_precheck_service.get(precheck_id)
    if task is None:
        raise HTTPException(status_code=404, detail="build precheck not found")
    return _build_precheck_view(task)


@router.get("/projects", response_model=ProjectsResponse)
async def list_projects() -> ProjectsResponse:
    return ProjectsResponse(items=[_project_view(item) for item in project_service.list_projects()])


@router.post("/projects", response_model=ProjectView)
async def create_project_endpoint(body: ProjectPayload) -> ProjectView:
    try:
        return _project_view(project_service.create_project(body.name, body.description))
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.get("/projects/{project_id}", response_model=ProjectView)
async def get_project_endpoint(project_id: str) -> ProjectView:
    project = project_service.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="project not found")
    return _project_view(project)


@router.put("/projects/{project_id}", response_model=ProjectView)
async def update_project_endpoint(project_id: str, body: ProjectPayload) -> ProjectView:
    try:
        return _project_view(
            project_service.update_project(
                project_id,
                name=body.name,
                description=body.description,
            )
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.delete("/projects/{project_id}")
async def delete_project_endpoint(project_id: str) -> dict:
    if not project_service.delete_project(project_id):
        raise HTTPException(status_code=404, detail="project not found")
    return {"ok": True}


@router.get("/projects/{project_id}/environments", response_model=ProjectEnvironmentsResponse)
async def list_project_environments_endpoint(project_id: str) -> ProjectEnvironmentsResponse:
    try:
        return ProjectEnvironmentsResponse(
            items=[
                _project_environment_view(item)
                for item in project_environment_service.list_environments(project_id)
            ]
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post("/projects/{project_id}/environments", response_model=ProjectEnvironmentView)
async def create_project_environment_endpoint(
    project_id: str,
    body: ProjectEnvironmentPayload,
) -> ProjectEnvironmentView:
    try:
        return _project_environment_view(
            project_environment_service.create_environment(project_id, body.name)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post("/projects/{project_id}/environments/{name}/set-default", response_model=ProjectEnvironmentView)
async def set_default_project_environment_endpoint(project_id: str, name: str) -> ProjectEnvironmentView:
    try:
        return _project_environment_view(
            project_environment_service.set_default_environment(project_id, name)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.delete("/projects/{project_id}/environments/{name}")
async def delete_project_environment_endpoint(project_id: str, name: str) -> dict:
    try:
        if not project_environment_service.delete_environment(project_id, name):
            raise HTTPException(status_code=404, detail="project environment not found")
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return {"ok": True}


@router.get("/projects/{project_id}/networks", response_model=ProjectNetworksResponse)
async def list_project_networks_endpoint(project_id: str) -> ProjectNetworksResponse:
    try:
        return ProjectNetworksResponse(
            items=[
                _project_network_view(item)
                for item in project_network_service.list_networks(project_id)
            ]
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post("/projects/{project_id}/networks", response_model=ProjectNetworksResponse)
async def create_project_network_endpoint(
    project_id: str,
    body: ProjectNetworkPayload,
) -> ProjectNetworksResponse:
    try:
        result = project_network_service.create_network(
            project_id,
            body.name,
            body.docker_name or None,
        )
        items = result if isinstance(result, list) else [result]
        return ProjectNetworksResponse(items=[_project_network_view(item) for item in items])
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.put("/projects/{project_id}/networks/{network_id}", response_model=ProjectNetworkView)
async def update_project_network_endpoint(
    project_id: str,
    network_id: str,
    body: ProjectNetworkPayload,
) -> ProjectNetworkView:
    try:
        return _project_network_view(
            project_network_service.update_network(
                project_id,
                network_id,
                body.name,
                body.docker_name,
            )
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.delete("/projects/{project_id}/networks/{network_id}")
async def delete_project_network_endpoint(project_id: str, network_id: str) -> dict:
    try:
        if not project_network_service.delete_network(project_id, network_id):
            raise HTTPException(status_code=404, detail="project network not found")
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return {"ok": True}


@router.get("/image-registries", response_model=ImageRegistriesResponse)
async def list_image_registries_endpoint() -> ImageRegistriesResponse:
    return ImageRegistriesResponse(
        items=[_image_registry_view(item) for item in image_registry_service.list_registries()]
    )


@router.post("/image-registries", response_model=ImageRegistryView)
async def create_image_registry_endpoint(body: ImageRegistryPayload) -> ImageRegistryView:
    try:
        return _image_registry_view(image_registry_service.create_registry(**body.model_dump()))
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.put("/image-registries/{registry_id}", response_model=ImageRegistryView)
async def update_image_registry_endpoint(
    registry_id: str,
    body: ImageRegistryPayload,
) -> ImageRegistryView:
    try:
        return _image_registry_view(
            image_registry_service.update_registry(registry_id, **body.model_dump())
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.get("/image-registry-catalog", response_model=ImageRegistryCatalogResponse)
async def get_image_registry_catalog_endpoint() -> ImageRegistryCatalogResponse:
    return _image_registry_catalog_response(image_registry_service.get_catalog())


@router.post("/image-namespaces", response_model=ImageNamespaceView)
async def create_image_namespace_endpoint(
    body: ImageNamespacePayload,
) -> ImageNamespaceView:
    try:
        return _image_namespace_view(
            image_registry_service.create_namespace(**body.model_dump()),
        )
    except RegistryClientError as exc:
        raise _map_registry_client_error(exc)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.put("/image-namespaces/{namespace_id}", response_model=ImageNamespaceView)
async def update_image_namespace_endpoint(
    namespace_id: str,
    body: ImageNamespacePayload,
) -> ImageNamespaceView:
    try:
        namespace = image_registry_service.update_namespace(
            namespace_id,
            **body.model_dump(),
        )
        return _image_namespace_view(
            namespace,
            image_registry_service.count_repositories(namespace.id),
        )
    except RegistryClientError as exc:
        raise _map_registry_client_error(exc)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.delete("/image-namespaces/{namespace_id}")
async def delete_image_namespace_endpoint(namespace_id: str) -> dict:
    try:
        image_registry_service.delete_namespace(namespace_id)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return {"ok": True}


@router.post(
    "/image-namespaces/{namespace_id}/sync-repositories",
    response_model=NamespaceRepositorySyncResponse,
)
async def sync_namespace_image_repositories_endpoint(
    namespace_id: str,
) -> NamespaceRepositorySyncResponse:
    try:
        result = image_registry_service.sync_namespace_repositories(namespace_id)
        return NamespaceRepositorySyncResponse(
            items=[_image_repository_view(item) for item in result.repositories],
            created_count=result.created_count,
            existing_count=result.existing_count,
        )
    except RegistryClientError as exc:
        raise _map_registry_client_error(exc)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.get("/image-repositories", response_model=ImageRepositoriesResponse)
async def list_image_repositories_endpoint(
    registry_id: str | None = None,
) -> ImageRepositoriesResponse:
    try:
        return ImageRepositoriesResponse(
            items=[
                _image_repository_view(item)
                for item in image_registry_service.list_repositories(registry_id)
            ]
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post("/image-repositories", response_model=ImageRepositoryView)
async def create_image_repository_endpoint(
    body: ImageRepositoryPayload,
) -> ImageRepositoryView:
    try:
        return _image_repository_view(
            image_registry_service.create_repository(**body.model_dump())
        )
    except RegistryClientError as exc:
        raise _map_registry_client_error(exc)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post(
    "/image-repositories/check-remote",
    response_model=RemoteRepositoryCheckResponse,
)
async def check_remote_image_repository_endpoint(
    body: ImageRepositoryPayload,
) -> RemoteRepositoryCheckResponse:
    try:
        return RemoteRepositoryCheckResponse(
            exists=image_registry_service.remote_repository_exists(
                body.namespace_id,
                body.name,
            )
        )
    except RegistryClientError as exc:
        raise _map_registry_client_error(exc)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post("/image-repositories/create-remote")
async def create_remote_image_repository_endpoint(
    body: ImageRepositoryPayload,
) -> dict:
    try:
        image_registry_service.create_remote_repository(body.namespace_id, body.name)
    except RegistryClientError as exc:
        raise _map_registry_client_error(exc)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return {"ok": True}


@router.get(
    "/image-repositories/{repository_id}",
    response_model=ImageRepositoryDetailView,
)
async def get_image_repository_endpoint(
    repository_id: str,
) -> ImageRepositoryDetailView:
    try:
        return _image_repository_detail_view(
            image_registry_service.get_repository_detail(repository_id)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.put("/image-repositories/{repository_id}", response_model=ImageRepositoryView)
async def update_image_repository_endpoint(
    repository_id: str,
    body: ImageRepositoryPayload,
) -> ImageRepositoryView:
    try:
        return _image_repository_view(
            image_registry_service.update_repository(repository_id, **body.model_dump())
        )
    except RegistryClientError as exc:
        raise _map_registry_client_error(exc)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.delete("/image-repositories/{repository_id}")
async def delete_image_repository_endpoint(repository_id: str) -> dict:
    try:
        image_registry_service.delete_repository(repository_id)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return {"ok": True}


@router.post("/image-repositories/{repository_id}/delete-remote")
async def delete_remote_image_repository_endpoint(repository_id: str) -> dict:
    try:
        image_registry_service.delete_remote_repository(repository_id)
    except RegistryClientError as exc:
        raise _map_registry_client_error(exc)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return {"ok": True}


@router.get(
    "/image-repositories/{repository_id}/tags",
    response_model=ImageTagsResponse,
)
async def list_image_tags_endpoint(repository_id: str) -> ImageTagsResponse:
    try:
        return ImageTagsResponse(
            items=[
                _image_tag_view(item)
                for item in image_registry_service.list_tags(repository_id)
            ]
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post(
    "/image-repositories/{repository_id}/sync-tags",
    response_model=ImageTagsResponse,
)
async def sync_image_tags_endpoint(repository_id: str) -> ImageTagsResponse:
    try:
        return ImageTagsResponse(
            items=[
                _image_tag_view(item)
                for item in image_registry_service.sync_tags(repository_id)
            ]
        )
    except RegistryClientError as exc:
        raise _map_registry_client_error(exc)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.get("/projects/{project_id}/services", response_model=ServicesResponse)
async def list_services_endpoint(project_id: str) -> ServicesResponse:
    try:
        services = service_service.list_services(project_id)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return ServicesResponse(items=[_service_view(item) for item in services])


@router.post("/projects/{project_id}/services", response_model=ServiceView)
async def create_service_endpoint(project_id: str, body: ServicePayload) -> ServiceView:
    try:
        return _service_view(
            service_service.create_service(
                project_id=project_id,
                **body.model_dump(),
            )
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post("/projects/{project_id}/services/compose/parse", response_model=ServicePayload)
async def parse_compose_service_config_endpoint(
    project_id: str,
    body: ComposeServiceConfigRequest,
) -> ServicePayload:
    if project_service.get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="project not found")
    try:
        return ServicePayload(
            **parse_compose_service_config(body.content, image_registry_service)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.get("/projects/{project_id}/services/{service_id}", response_model=ServiceView)
async def get_service_endpoint(project_id: str, service_id: str) -> ServiceView:
    service = service_service.get_service(project_id, service_id)
    if service is None:
        raise HTTPException(status_code=404, detail="service not found")
    return _service_view(service)


@router.put("/projects/{project_id}/services/{service_id}", response_model=ServiceView)
async def update_service_endpoint(project_id: str, service_id: str, body: ServicePayload) -> ServiceView:
    try:
        return _service_view(
            service_service.update_service(
                project_id,
                service_id,
                **body.model_dump(),
            )
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.delete("/projects/{project_id}/services/{service_id}")
async def delete_service_endpoint(project_id: str, service_id: str) -> dict:
    if not service_service.delete_service(project_id, service_id):
        raise HTTPException(status_code=404, detail="service not found")
    return {"ok": True}


@router.post(
    "/projects/{project_id}/services/{service_id}/environments/{name}/enable",
    response_model=ServiceEnvironmentView,
)
async def enable_service_environment_endpoint(
    project_id: str,
    service_id: str,
    name: str,
) -> ServiceEnvironmentView:
    try:
        return _service_environment_view(
            service_service.enable_environment(project_id, service_id, name)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.put(
    "/projects/{project_id}/services/{service_id}/environments/{name}",
    response_model=ServiceEnvironmentView,
)
async def update_service_environment_endpoint(
    project_id: str,
    service_id: str,
    name: str,
    body: ServiceEnvironmentPayload,
) -> ServiceEnvironmentView:
    try:
        return _service_environment_view(
            service_service.update_environment(
                project_id,
                service_id,
                name,
                **body.model_dump(),
            )
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.delete("/projects/{project_id}/services/{service_id}/environments/{name}")
async def delete_service_environment_endpoint(project_id: str, service_id: str, name: str) -> dict:
    try:
        if not service_service.delete_environment(project_id, service_id, name):
            raise HTTPException(status_code=404, detail="service environment not found")
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return {"ok": True}


@router.get(
    "/projects/{project_id}/services/{service_id}/container",
    response_model=ContainerStatusView,
)
async def get_container_status_endpoint(
    project_id: str,
    service_id: str,
    env: str | None = None,
) -> ContainerStatusView:
    try:
        return _container_status_view(
            await container_runtime_service.get_status(project_id, service_id, env)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.get(
    "/projects/{project_id}/services/{service_id}/container/resources/history",
    response_model=ContainerResourceHistoryView,
)
async def get_container_resource_history_endpoint(
    project_id: str,
    service_id: str,
    env: str | None = None,
) -> ContainerResourceHistoryView:
    try:
        return _container_resource_history_view(
            await container_runtime_service.get_resource_history(project_id, service_id, env)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.get(
    "/projects/{project_id}/services/{service_id}/container/logs",
    response_model=ContainerLogsView,
)
async def get_container_logs_endpoint(
    project_id: str,
    service_id: str,
    env: str | None = None,
) -> ContainerLogsView:
    try:
        return _container_logs_view(
            await container_runtime_service.get_logs(project_id, service_id, env)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post(
    "/projects/{project_id}/services/{service_id}/container/stop",
    response_model=ContainerActionResponse,
)
async def stop_container_endpoint(
    project_id: str,
    service_id: str,
    env: str | None = None,
) -> ContainerActionResponse:
    try:
        return _container_action_response(
            await container_runtime_service.stop(project_id, service_id, env)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post(
    "/projects/{project_id}/services/{service_id}/container/start",
    response_model=ContainerActionResponse,
)
async def start_container_endpoint(
    project_id: str,
    service_id: str,
    env: str | None = None,
) -> ContainerActionResponse:
    try:
        return _container_action_response(
            await container_runtime_service.start(project_id, service_id, env)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post(
    "/projects/{project_id}/services/{service_id}/container/restart",
    response_model=ContainerActionResponse,
)
async def restart_container_endpoint(
    project_id: str,
    service_id: str,
    env: str | None = None,
) -> ContainerActionResponse:
    try:
        return _container_action_response(
            await container_runtime_service.restart(project_id, service_id, env)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post(
    "/projects/{project_id}/services/{service_id}/container/delete",
    response_model=ContainerActionResponse,
)
async def delete_container_endpoint(
    project_id: str,
    service_id: str,
    env: str | None = None,
) -> ContainerActionResponse:
    try:
        return _container_action_response(
            await container_runtime_service.delete(project_id, service_id, env)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post(
    "/projects/{project_id}/services/{service_id}/deployments",
    response_model=CreateTaskResponse,
)
async def create_deployment_endpoint(
    project_id: str,
    service_id: str,
    body: CreateDeploymentRequest,
    background_tasks: BackgroundTasks,
) -> CreateTaskResponse:
    try:
        deployment = deployment_service.start_deployment(
            project_id,
            service_id,
            body.environment_name,
            body.image_tag,
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    background_tasks.add_task(deployment_service.run_deployment_job, deployment.id)
    return CreateTaskResponse(id=deployment.id)


@router.get(
    "/projects/{project_id}/services/{service_id}/deployments",
    response_model=DeploymentsResponse,
)
async def list_deployments_endpoint(
    project_id: str,
    service_id: str,
    env: str | None = None,
) -> DeploymentsResponse:
    return DeploymentsResponse(
        items=[
            _deployment_view(item)
            for item in deployment_service.list_deployments(project_id, service_id, env)
        ]
    )


@router.get("/deployments/{deployment_id}", response_model=DeploymentView)
async def get_deployment_endpoint(deployment_id: str) -> DeploymentView:
    deployment = deployment_service.get_deployment(deployment_id)
    if deployment is None:
        raise HTTPException(status_code=404, detail="deployment not found")
    return _deployment_view(deployment)


@router.post(
    "/projects/{project_id}/services/{service_id}/image-builds",
    response_model=CreateTaskResponse,
)
async def create_image_build_endpoint(
    project_id: str,
    service_id: str,
    body: CreateImageBuildRequest,
    background_tasks: BackgroundTasks,
) -> CreateTaskResponse:
    try:
        build = image_build_service.start_build(
            project_id,
            service_id,
            body.git_branch,
            body.image_tag,
            tag_mode=body.tag_mode,
            commit_sha=body.commit_sha,
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    background_tasks.add_task(image_build_service.run_build_job, build.id)
    return CreateTaskResponse(id=build.id)


@router.get(
    "/projects/{project_id}/services/{service_id}/image-builds",
    response_model=ImageBuildsResponse,
)
async def list_image_builds_endpoint(
    project_id: str,
    service_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
) -> ImageBuildsResponse:
    result = image_build_service.list_builds(
        project_id,
        service_id,
        page=page,
        page_size=page_size,
    )
    return ImageBuildsResponse(
        items=[_image_build_view(item) for item in result.items],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
    )


@router.get(
    "/projects/{project_id}/services/{service_id}/image-build-branches",
    response_model=ImageBuildBranchesResponse,
)
async def list_image_build_branches_endpoint(
    project_id: str,
    service_id: str,
) -> ImageBuildBranchesResponse:
    try:
        return ImageBuildBranchesResponse(
            items=await image_build_service.list_remote_branches(project_id, service_id)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.get("/image-builds/{build_id}", response_model=ImageBuildView)
async def get_image_build_endpoint(build_id: str) -> ImageBuildView:
    build = image_build_service.get_build(build_id)
    if build is None:
        raise HTTPException(status_code=404, detail="image build not found")
    return _image_build_view(build)


@router.post("/commands", response_model=CreateCommandResponse)
async def create_command_endpoint(body: CreateCommandRequest) -> CreateCommandResponse:
    """创建命令任务并通过 WS 向 Agent 广播 command.push。

    MVP 中不区分目标 Agent，仅做简单广播。
    """

    task_uuid = create_command(body)

    payload = CommandPushPayload(
        task_uuid=task_uuid,
        command=body.command,
        correlationId=str(uuid.uuid4()),
        timeoutSeconds=body.timeoutSeconds,
        workDir=body.workDir,
    )

    # 广播给所有在线 Agent。
    await manager.broadcast_command(payload)

    return CreateCommandResponse(task_uuid=task_uuid)


@router.get("/commands/{task_uuid}", response_model=CommandStatusResponse)
async def get_command_status_endpoint(task_uuid: str) -> CommandStatusResponse:
    """按 task_uuid 查询命令状态与结果。"""

    status = get_command_status(task_uuid)
    if status is None:
        raise HTTPException(status_code=404, detail="command not found")
    return status


@router.get("/agents", response_model=AgentsResponse)
async def list_agents() -> AgentsResponse:
    """返回在线 + 已持久化离线 Agent 列表。"""

    agents = []
    persisted = {record.device_id: record for record in agent_registry.list_agents()}
    all_device_ids = set(persisted.keys()) | set(manager.active_connections.keys())

    for device_id in sorted(all_device_ids):
        metrics = manager.get_last_metrics(device_id)
        record = persisted.get(device_id)
        agents.append(
            AgentInfo(
                device_id=device_id,
                online=device_id in manager.active_connections,
                hasDeviceToken=manager.has_valid_token(device_id),
                lastHeartbeat=manager.get_last_heartbeat(device_id),
                cpuPercent=metrics.cpuPercent if metrics else None,
                memPercent=metrics.memPercent if metrics else None,
                memUsed=metrics.memUsed if metrics else None,
                memTotal=metrics.memTotal if metrics else None,
                remark=record.remark if record else None,
            )
        )

    return AgentsResponse(agents=agents)


@router.put("/agents/{device_id}/remark", response_model=UpdateAgentRemarkResponse)
async def update_agent_remark(
    device_id: str, body: UpdateAgentRemarkRequest
) -> UpdateAgentRemarkResponse:
    """更新某个 Agent 的备注（持久化到 agent registry）。"""

    saved = agent_registry.set_remark(device_id, body.remark)
    return UpdateAgentRemarkResponse(device_id=device_id, remark=saved)



@router.get(
    "/agents/{device_id}/commands",
    response_model=AgentCommandHistoryResponse,
)
async def list_agent_commands(device_id: str) -> AgentCommandHistoryResponse:
    """返回某个 Agent 参与过的历史命令，按时间倒序。"""

    items = list_commands_for_agent(device_id)
    return AgentCommandHistoryResponse(device_id=device_id, items=items)


@router.post(
    "/agents/{device_id}/terminal-sessions",
    response_model=CreateTerminalSessionResponse,
)
async def create_terminal_session(
    device_id: str, body: CreateTerminalSessionRequest
) -> CreateTerminalSessionResponse:
    if not manager.has_connection(device_id):
        raise HTTPException(status_code=503, detail="agent is offline")

    session = terminal_sessions.create_session(
        device_id=device_id,
        shell=body.shell,
        cwd=body.cwd,
        env=body.env,
        cols=body.cols,
        rows=body.rows,
        title=body.title or body.shell.rsplit("/", 1)[-1],
    )

    payload = TerminalSessionOpenPayload(
        requestId=str(uuid.uuid4()),
        sessionId=session.sessionId,
        deviceId=device_id,
        shell=body.shell,
        cwd=body.cwd,
        env=body.env,
        cols=body.cols,
        rows=body.rows,
        title=session.title,
    )
    await manager.send_event(device_id, "terminal.session.open", payload.model_dump())
    return CreateTerminalSessionResponse(session=session)


@router.get(
    "/agents/{device_id}/terminal-sessions",
    response_model=ListTerminalSessionsResponse,
)
async def list_terminal_sessions(device_id: str) -> ListTerminalSessionsResponse:
    return ListTerminalSessionsResponse(items=terminal_sessions.list_sessions_for_device(device_id))


@router.get(
    "/agents/{device_id}/terminal-sessions/{session_id}",
    response_model=TerminalSessionSnapshot,
)
async def get_terminal_session(
    device_id: str, session_id: str
) -> TerminalSessionSnapshot:
    snapshot = terminal_sessions.get_snapshot(session_id)
    if snapshot is None or snapshot.session.deviceId != device_id:
        raise HTTPException(status_code=404, detail="terminal session not found")
    snapshot.connectedClients = manager.count_terminal_clients(session_id)
    return snapshot


@router.patch(
    "/agents/{device_id}/terminal-sessions/{session_id}",
    response_model=CreateTerminalSessionResponse,
)
async def update_terminal_session(
    device_id: str, session_id: str, body: UpdateTerminalSessionRequest
) -> CreateTerminalSessionResponse:
    session = terminal_sessions.get_session(session_id)
    if session is None or session.deviceId != device_id:
        raise HTTPException(status_code=404, detail="terminal session not found")
    updated = terminal_sessions.update_session_title(session_id, body.title)
    return CreateTerminalSessionResponse(session=updated)


@router.delete(
    "/agents/{device_id}/terminal-sessions/{session_id}",
    response_model=DeleteTerminalSessionResponse,
)
async def delete_terminal_session(
    device_id: str, session_id: str
) -> DeleteTerminalSessionResponse:
    session = terminal_sessions.get_session(session_id)
    if session is None or session.deviceId != device_id:
        raise HTTPException(status_code=404, detail="terminal session not found")

    if manager.has_connection(device_id):
        terminal_sessions.mark_closing(session_id, "client_closed")
        payload = TerminalSessionClosePayload(sessionId=session_id, reason="client_closed")
        await manager.send_event(device_id, "terminal.session.close", payload.model_dump())
    else:
        terminal_sessions.mark_closed(session_id, exit_code=None, reason="agent_offline")

    return DeleteTerminalSessionResponse(ok=True)
