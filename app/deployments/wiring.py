from __future__ import annotations

from ..db.session import SessionLocal
from ..image_registries import ImageRegistryService, create_registry_client
from ..image_registries.scheduler import ImageRegistrySyncScheduler
from ..config import settings
from ..image_registries.repositories import PostgresImageRegistryRepository
from ..services.runtime_operations import runtime_operation_service
from .repositories import (
    PostgresDeploymentRepository,
    PostgresImageBuildRepository,
    PostgresProjectEnvironmentRepository,
    PostgresProjectNetworkRepository,
    PostgresProjectRepository,
    PostgresServiceEnvironmentRepository,
    PostgresServiceRepository,
)
from .runner import AgentCommandExecutor, DockerDeploymentRunner, DockerImageBuildRunner
from .github_app import GitHubAppClient
from .services import (
    DeploymentService,
    ImageBuildService,
    ProjectEnvironmentService,
    ProjectNetworkService,
    ProjectService,
    ServiceService,
)
from .containers import ContainerRuntimeService, InMemoryContainerResourceHistoryStore
from .prechecks import BuildPrecheckService, InMemoryBuildPrecheckStore
from .redis_store import RedisBuildNumberStore, UnavailableBuildNumberStore


def _build_number_store():
    try:
        import redis
    except ImportError:
        return UnavailableBuildNumberStore("redis dependency is not installed")
    client = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)
    return RedisBuildNumberStore(client)


def _agent_exists(agent_id: str) -> bool:
    if not agent_id:
        return False
    from ..services.agent_registry import agent_registry
    from ..ws.manager import manager

    return (
        manager.has_connection(agent_id)
        or manager.has_valid_token(agent_id)
        or agent_registry.get_agent(agent_id) is not None
    )


def _agent_online(agent_id: str) -> bool:
    from ..ws.manager import manager

    return manager.has_connection(agent_id)


project_repository = PostgresProjectRepository(SessionLocal)
project_environment_repository = PostgresProjectEnvironmentRepository(SessionLocal)
project_network_repository = PostgresProjectNetworkRepository(SessionLocal)
service_repository = PostgresServiceRepository(SessionLocal)
service_environment_repository = PostgresServiceEnvironmentRepository(SessionLocal)
deployment_repository = PostgresDeploymentRepository(SessionLocal)
image_build_repository = PostgresImageBuildRepository(SessionLocal)
image_registry_repository = PostgresImageRegistryRepository(SessionLocal)

project_service = ProjectService(project_repository, project_environment_repository)
project_network_service = ProjectNetworkService(
    project_network_repository,
    project_repository,
    project_environment_repository,
)
project_environment_service = ProjectEnvironmentService(
    project_environment_repository,
    project_repository,
    on_environment_created=project_network_service.ensure_environment_networks,
)
image_registry_service = ImageRegistryService(
    image_registry_repository,
    client_factory=create_registry_client,
)
image_registry_sync_scheduler = ImageRegistrySyncScheduler(
    image_registry_service,
    interval_seconds=settings.IMAGE_REGISTRY_SYNC_INTERVAL_SECONDS,
)
service_service = ServiceService(
    service_repository,
    project_repository,
    project_environment_repository,
    service_environment_repository,
    agent_exists=_agent_exists,
    image_registry_service=image_registry_service,
    network_repository=project_network_repository,
)
deployment_runner = DockerDeploymentRunner(runtime_operation_service)
image_build_runner = DockerImageBuildRunner(AgentCommandExecutor())
github_app_client = GitHubAppClient(
    settings.GITHUB_APP_ID,
    settings.GITHUB_APP_PRIVATE_KEY,
    settings.GITHUB_API_URL,
)
build_number_store = _build_number_store()
build_precheck_service = BuildPrecheckService(
    InMemoryBuildPrecheckStore(),
    AgentCommandExecutor(),
    agent_exists=_agent_exists,
    agent_online=_agent_online,
    github_credentials=github_app_client,
)
container_resource_history_store = InMemoryContainerResourceHistoryStore()
container_runtime_service = ContainerRuntimeService(
    service_repository,
    project_repository,
    service_environment_repository,
    project_environment_repository,
    AgentCommandExecutor(),
    agent_online=_agent_online,
    history_store=container_resource_history_store,
)
deployment_service = DeploymentService(
    deployment_repository,
    service_repository,
    service_environment_repository,
    project_repository,
    deployment_runner,
    agent_online=_agent_online,
    image_registry_service=image_registry_service,
)
image_build_service = ImageBuildService(
    image_build_repository,
    service_repository,
    project_repository,
    image_build_runner,
    agent_online=_agent_online,
    image_registry_service=image_registry_service,
    github_credentials=github_app_client,
    build_number_store=build_number_store,
)
