from __future__ import annotations

from collections.abc import Callable

from celery import Celery
from dishka import Container, Provider, Scope, make_container, provide
from sqlalchemy.orm import sessionmaker

from ..core.config import Settings, settings
from ..infrastructure.database import SessionLocal
from ..modules.image_registries import ImageRegistryService
from ..infrastructure.registry import create_registry_client
from ..modules.image_registries.repository import PostgresImageRegistryRepository
from ..modules.agents.runtime_operations import (
    RuntimeOperationService,
)
from ..modules.agents.commands import DurableAgentCommandStore
from ..modules.workflows.dispatcher import WorkflowOutboxDispatcher
from ..modules.workflows.engine import WorkflowEngine
from ..modules.workflows.registry import WorkflowRegistry
from ..modules.workflows.repository import PostgresWorkflowRepository
from ..modules.workflows.service import WorkflowLauncher
from ..modules.workflows.activities import AgentActivityLauncher
from .workflow_resources import PostgresWorkflowResourceLinker
from ..modules.image_builds.workflow import (
    BuildPrecheckWorkflowDefinition,
    BuildPrecheckWorkflowHandler,
    ImageBuildWorkflowDefinition,
    ImageBuildWorkflowHandler,
)
from ..modules.deployments.workflow import DeployWorkflowDefinition, DeployWorkflowHandler
from ..modules.deliveries.workflow import (
    DeliveryDeployChildHandler,
    DeliveryWorkflowDefinition,
    DeliveryWorkflowHandler,
)
from ..modules.container_runtime.history import PostgresContainerResourceHistoryStore
from ..modules.container_runtime.service import ContainerRuntimeService
from ..modules.container_runtime.snapshots import PostgresContainerRuntimeSnapshotStore
from ..infrastructure.github import GitHubAppClient
from ..infrastructure.redis import BuildNumberStore, RedisBuildNumberStore, UnavailableBuildNumberStore
from ..modules.deployments.repository import PostgresDeploymentRepository
from ..modules.deliveries.repository import DeliveryRepository
from ..modules.image_builds.repository import PostgresImageBuildRepository
from ..modules.projects.repository import (
    PostgresProjectEnvironmentRepository,
    PostgresProjectNetworkRepository,
    PostgresProjectRepository,
)
from ..modules.services.repository import (
    PostgresServiceEnvironmentRepository,
    PostgresServiceRepository,
)
from ..infrastructure.agent_execution import DurableAgentCommandExecutor
from ..modules.deployments.service import DeploymentService
from ..modules.deployment_creation.service import DeploymentCreationService
from ..modules.deliveries.service import DeliveryService
from ..modules.image_builds.service import ImageBuildService
from ..modules.projects.service import ProjectEnvironmentService, ProjectNetworkService, ProjectService
from ..modules.projects.access import ProjectAccessService
from ..modules.users.repository import PostgresUserRepository
from ..modules.users.service import UserService
from ..modules.services.service import ServiceService


class ApplicationProvider(Provider):
    scope = Scope.APP

    def __init__(
        self,
        *,
        session_factory: sessionmaker,
        app_settings: Settings,
        celery: Celery,
        registry_client_factory: Callable,
        runtime_operation_service: RuntimeOperationService | None,
    ) -> None:
        super().__init__()
        self._session_factory = session_factory
        self._settings = app_settings
        self._celery = celery
        self._registry_client_factory = registry_client_factory
        self._runtime_operation_service = runtime_operation_service

    @provide
    def session_factory(self) -> sessionmaker:
        return self._session_factory

    @provide
    def app_settings(self) -> Settings:
        return self._settings

    @provide
    def celery(self) -> Celery:
        return self._celery

    @provide
    def project_repository(self, factory: sessionmaker) -> PostgresProjectRepository:
        return PostgresProjectRepository(factory)

    @provide
    def user_repository(self, factory: sessionmaker) -> PostgresUserRepository:
        return PostgresUserRepository(factory)

    @provide
    def user_service(self, repository: PostgresUserRepository) -> UserService:
        return UserService(repository)

    @provide
    def project_access_service(self, factory: sessionmaker) -> ProjectAccessService:
        return ProjectAccessService(factory)

    @provide
    def project_environment_repository(self, factory: sessionmaker) -> PostgresProjectEnvironmentRepository:
        return PostgresProjectEnvironmentRepository(factory)

    @provide
    def project_network_repository(self, factory: sessionmaker) -> PostgresProjectNetworkRepository:
        return PostgresProjectNetworkRepository(factory)

    @provide
    def service_repository(self, factory: sessionmaker) -> PostgresServiceRepository:
        return PostgresServiceRepository(factory)

    @provide
    def service_environment_repository(self, factory: sessionmaker) -> PostgresServiceEnvironmentRepository:
        return PostgresServiceEnvironmentRepository(factory)

    @provide
    def deployment_repository(self, factory: sessionmaker) -> PostgresDeploymentRepository:
        return PostgresDeploymentRepository(factory)

    @provide
    def delivery_repository(self, factory: sessionmaker) -> DeliveryRepository:
        return DeliveryRepository(factory)

    @provide
    def image_build_repository(self, factory: sessionmaker) -> PostgresImageBuildRepository:
        return PostgresImageBuildRepository(factory)

    @provide
    def image_registry_repository(self, factory: sessionmaker) -> PostgresImageRegistryRepository:
        return PostgresImageRegistryRepository(factory)

    @provide
    def command_store(self, factory: sessionmaker) -> DurableAgentCommandStore:
        return DurableAgentCommandStore(factory)

    @provide
    def command_executor(self, store: DurableAgentCommandStore) -> DurableAgentCommandExecutor:
        return DurableAgentCommandExecutor(store)

    @provide
    def container_resource_history_store(
        self, factory: sessionmaker
    ) -> PostgresContainerResourceHistoryStore:
        return PostgresContainerResourceHistoryStore(factory)

    @provide
    def container_runtime_snapshot_store(
        self, factory: sessionmaker
    ) -> PostgresContainerRuntimeSnapshotStore:
        return PostgresContainerRuntimeSnapshotStore(factory)

    @provide
    def project_service(
        self,
        repository: PostgresProjectRepository,
        environment_repository: PostgresProjectEnvironmentRepository,
    ) -> ProjectService:
        return ProjectService(repository, environment_repository)

    @provide
    def project_network_service(
        self,
        repository: PostgresProjectNetworkRepository,
        project_repository: PostgresProjectRepository,
        environment_repository: PostgresProjectEnvironmentRepository,
    ) -> ProjectNetworkService:
        return ProjectNetworkService(repository, project_repository, environment_repository)

    @provide
    def project_environment_service(
        self,
        repository: PostgresProjectEnvironmentRepository,
        project_repository: PostgresProjectRepository,
        network_service: ProjectNetworkService,
    ) -> ProjectEnvironmentService:
        return ProjectEnvironmentService(
            repository,
            project_repository,
            on_environment_created=network_service.ensure_environment_networks,
        )

    @provide
    def image_registry_service(
        self,
        repository: PostgresImageRegistryRepository,
    ) -> ImageRegistryService:
        return ImageRegistryService(
            repository,
            client_factory=self._registry_client_factory,
        )

    @provide
    def service_service(
        self,
        repository: PostgresServiceRepository,
        project_repository: PostgresProjectRepository,
        project_environment_repository: PostgresProjectEnvironmentRepository,
        service_environment_repository: PostgresServiceEnvironmentRepository,
        image_registry_service: ImageRegistryService,
        network_repository: PostgresProjectNetworkRepository,
        session_factory: sessionmaker,
    ) -> ServiceService:
        return ServiceService(
            repository,
            project_repository,
            project_environment_repository,
            service_environment_repository,
            agent_exists=self._agent_exists,
            image_registry_service=image_registry_service,
            network_repository=network_repository,
        )

    @provide
    def runtime_operation_service(
        self,
        command_store: DurableAgentCommandStore,
    ) -> RuntimeOperationService:
        return self._runtime_operation_service or RuntimeOperationService(
            command_store=command_store
        )

    @provide
    def github_app_client(self, app_settings: Settings) -> GitHubAppClient:
        return GitHubAppClient(
            app_settings.GITHUB_APP_ID,
            app_settings.GITHUB_APP_PRIVATE_KEY,
            app_settings.GITHUB_API_URL,
        )

    @provide
    def build_number_store(self, app_settings: Settings) -> BuildNumberStore:
        try:
            import redis
        except ImportError:
            return UnavailableBuildNumberStore("redis dependency is not installed")
        client = redis.Redis.from_url(
            app_settings.CELERY_BROKER_URL,
            decode_responses=True,
        )
        return RedisBuildNumberStore(client)

    @provide
    def container_runtime_service(
        self,
        service_repository: PostgresServiceRepository,
        project_repository: PostgresProjectRepository,
        service_environment_repository: PostgresServiceEnvironmentRepository,
        executor: DurableAgentCommandExecutor,
        history_store: PostgresContainerResourceHistoryStore,
        snapshot_store: PostgresContainerRuntimeSnapshotStore,
        session_factory: sessionmaker,
    ) -> ContainerRuntimeService:
        return ContainerRuntimeService(
            service_repository,
            project_repository,
            service_environment_repository,
            executor,
            agent_online=self._agent_online(session_factory),
            history_store=history_store,
            snapshot_store=snapshot_store,
        )

    @provide
    def deployment_service(
        self,
        repository: PostgresDeploymentRepository,
        service_repository: PostgresServiceRepository,
        service_environment_repository: PostgresServiceEnvironmentRepository,
        project_repository: PostgresProjectRepository,
        image_registry_service: ImageRegistryService,
        session_factory: sessionmaker,
    ) -> DeploymentService:
        return DeploymentService(
            repository,
            service_repository,
            service_environment_repository,
            project_repository,
            agent_online=self._agent_online(session_factory),
            image_registry_service=image_registry_service,
        )

    @provide
    def image_build_service(
        self,
        repository: PostgresImageBuildRepository,
        service_repository: PostgresServiceRepository,
        project_repository: PostgresProjectRepository,
        image_registry_service: ImageRegistryService,
        github_client: GitHubAppClient,
        build_number_store: BuildNumberStore,
        session_factory: sessionmaker,
    ) -> ImageBuildService:
        return ImageBuildService(
            repository,
            service_repository,
            project_repository,
            agent_online=self._agent_online(session_factory),
            image_registry_service=image_registry_service,
            github_credentials=github_client,
            build_number_store=build_number_store,
        )

    @provide
    def delivery_service(
        self,
        repository: DeliveryRepository,
        image_build_service: ImageBuildService,
        deployment_service: DeploymentService,
        service_environment_repository: PostgresServiceEnvironmentRepository,
        container_runtime_service: ContainerRuntimeService,
    ) -> DeliveryService:
        return DeliveryService(
            repository,
            image_build_service,
            deployment_service,
            service_environment_repository,
            container_runtime_service,
        )

    @provide
    def deployment_creation_service(
        self,
        service_repository: PostgresServiceRepository,
        service_environment_repository: PostgresServiceEnvironmentRepository,
        image_registry_service: ImageRegistryService,
        github_client: GitHubAppClient,
        delivery_service: DeliveryService,
        deployment_service: DeploymentService,
    ) -> DeploymentCreationService:
        return DeploymentCreationService(
            service_repository,
            service_environment_repository,
            image_registry_service,
            github_client,
            delivery_service,
            deployment_service,
        )

    @provide
    def workflow_repository(self, factory: sessionmaker) -> PostgresWorkflowRepository:
        return PostgresWorkflowRepository(
            factory,
            log_max_chars=self._settings.COMMAND_OUTPUT_MAX_CHARS,
            attempt_lease_seconds=self._settings.WORKFLOW_ATTEMPT_LEASE_SECONDS,
        )

    @provide
    def workflow_registry(
        self,
        image_build_service: ImageBuildService,
        deployment_service: DeploymentService,
        delivery_service: DeliveryService,
        workflow_repository: PostgresWorkflowRepository,
        command_store: DurableAgentCommandStore,
        github_client: GitHubAppClient,
        session_factory: sessionmaker,
    ) -> WorkflowRegistry:
        activities = AgentActivityLauncher(command_store)
        registry = WorkflowRegistry()
        registry.register_definition(ImageBuildWorkflowDefinition())
        registry.register_definition(DeployWorkflowDefinition())
        registry.register_definition(DeliveryWorkflowDefinition())
        registry.register_definition(BuildPrecheckWorkflowDefinition())
        registry.register_handler(
            "image-build.step", ImageBuildWorkflowHandler(image_build_service, activities)
        )
        registry.register_handler(
            "deployment.step", DeployWorkflowHandler(deployment_service, activities)
        )
        registry.register_handler(
            "delivery.step",
            DeliveryWorkflowHandler(
                delivery_service,
                workflow_repository,
                activities,
            ),
        )
        registry.register_handler(
            "delivery.deploy-child", DeliveryDeployChildHandler()
        )
        registry.register_handler(
            "build-precheck.step",
            BuildPrecheckWorkflowHandler(
                activities,
                agent_exists=self._agent_exists,
                agent_online=self._agent_online(session_factory),
                github_credentials=github_client,
            ),
        )
        return registry

    @provide
    def workflow_launcher(
        self,
        repository: PostgresWorkflowRepository,
        registry: WorkflowRegistry,
        factory: sessionmaker,
    ) -> WorkflowLauncher:
        return WorkflowLauncher(
            repository,
            registry,
            PostgresWorkflowResourceLinker(factory),
        )

    @provide
    def workflow_engine(
        self,
        repository: PostgresWorkflowRepository,
        registry: WorkflowRegistry,
        launcher: WorkflowLauncher,
        command_store: DurableAgentCommandStore,
        delivery_service: DeliveryService,
    ) -> WorkflowEngine:
        return WorkflowEngine(
            repository,
            registry,
            launcher,
            external_execution_canceller=command_store,
            terminal_finalizer=lambda run: (
                delivery_service.repository.release_lease_for_workflow(run.id)
                if run.type == "delivery"
                else None
            ),
        )

    @provide
    def workflow_outbox_dispatcher(
        self,
        repository: PostgresWorkflowRepository,
        celery: Celery,
    ) -> WorkflowOutboxDispatcher:
        return WorkflowOutboxDispatcher(repository, celery)

    @staticmethod
    def _agent_exists(agent_id: str) -> bool:
        if not agent_id:
            return False
        from ..modules.agents.service import agent_registry
        from ..modules.agents.connection_manager import manager

        return (
            manager.has_connection(agent_id)
            or manager.has_valid_token(agent_id)
            or agent_registry.get_agent(agent_id) is not None
        )

    @staticmethod
    def _agent_online(session_factory: sessionmaker) -> Callable[[str], bool]:
        def check(agent_id: str) -> bool:
            from ..modules.agents.service import AgentPresenceRepository

            return AgentPresenceRepository(session_factory).is_online(agent_id)

        return check


def create_application_container(
    *,
    session_factory: sessionmaker = SessionLocal,
    app_settings: Settings = settings,
    celery: Celery | None = None,
    registry_client_factory: Callable = create_registry_client,
    runtime_operation_service: RuntimeOperationService | None = None,
) -> Container:
    if celery is None:
        from ..infrastructure.celery import celery_app

        celery = celery_app
    return make_container(
        ApplicationProvider(
            session_factory=session_factory,
            app_settings=app_settings,
            celery=celery,
            registry_client_factory=registry_client_factory,
            runtime_operation_service=runtime_operation_service,
        )
    )
