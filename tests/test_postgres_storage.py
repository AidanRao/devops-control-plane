from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone


class HealthyRegistryClient:
    def check_namespace(self, registry, namespace) -> None:
        return None

    def check_repository(self, registry, namespace, repository) -> None:
        return None


class PostgresStorageTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        from app.db.schema import metadata

        self.engine = create_engine("sqlite:///:memory:", future=True)
        metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine, future=True)

    def test_agent_registry_persists_tokens_and_remarks(self) -> None:
        from app.repositories.agents import PostgresAgentRepository
        from app.services.agent_registry import AgentRegistryService

        registry = AgentRegistryService(PostgresAgentRepository(self.session_factory))
        expires_at = datetime.now(timezone.utc) + timedelta(hours=1)

        registry.upsert_device_token("agent-1", "token-value", expires_at)
        registry.set_remark("agent-1", "local")

        reloaded = AgentRegistryService(PostgresAgentRepository(self.session_factory))
        record = reloaded.get_agent("agent-1")

        self.assertIsNotNone(record)
        self.assertEqual(record.remark, "local")
        self.assertEqual(record.device_token, "token-value")
        self.assertEqual(record.token_expires_at.replace(microsecond=0), expires_at.replace(microsecond=0))

    def test_commands_persist_request_and_aggregate_results(self) -> None:
        from app.repositories.commands import PostgresCommandStore
        from app.schemas.rest import CommandResultSummary, CreateCommandRequest

        store = PostgresCommandStore(self.session_factory)
        task_uuid = store.create_command(
            CreateCommandRequest(targets=["agent-1"], command="uptime", timeoutSeconds=10)
        )

        store.update_result(
            task_uuid,
            "agent-1",
            CommandResultSummary(
                agent_id="agent-1",
                status="Running",
                stdout="part 1",
            ),
        )
        store.update_result(
            task_uuid,
            "agent-1",
            CommandResultSummary(
                agent_id="agent-1",
                status="Finished",
                exitCode=0,
                stdout=" done",
            ),
        )

        status = store.get_command_status(task_uuid)
        history = store.list_commands_for_agent("agent-1")

        self.assertEqual(status.status, "Succeeded")
        self.assertEqual(status.results[0].stdout, "part 1 done")
        self.assertEqual(history[0].command, "uptime")
        self.assertEqual(history[0].exitCode, 0)

    def test_terminal_sessions_persist_snapshot_and_replay(self) -> None:
        from app.repositories.terminal_sessions import PostgresTerminalSessionStore

        store = PostgresTerminalSessionStore(self.session_factory)
        session = store.create_session(
            device_id="agent-1",
            shell="/bin/zsh",
            cwd="/srv",
            env={"TERM": "xterm"},
            cols=120,
            rows=32,
            title="zsh",
        )
        store.mark_opened(
            session_id=session.sessionId,
            agent_session_ref="agent-ref",
            shell_pid=123,
            cwd="/srv/app",
            title="app",
        )
        store.append_output_chunk(
            session_id=session.sessionId,
            seq=1,
            stream="stdout",
            data="hello",
            cwd="/srv/app",
            title="app",
            is_binary=False,
        )

        reloaded = PostgresTerminalSessionStore(self.session_factory)
        snapshot = reloaded.get_snapshot(session.sessionId)
        replay = reloaded.replay_after(session.sessionId, 0)

        self.assertEqual(snapshot.session.status, "open")
        self.assertEqual(snapshot.seq, 1)
        self.assertEqual(replay[0]["data"], "hello")

    def test_project_network_repository_persists_networks(self) -> None:
        from app.deployments.repositories import (
            PostgresProjectEnvironmentRepository,
            PostgresProjectNetworkRepository,
            PostgresProjectRepository,
        )
        from app.deployments.services import ProjectNetworkService, ProjectService

        project_repo = PostgresProjectRepository(self.session_factory)
        environment_repo = PostgresProjectEnvironmentRepository(self.session_factory)
        network_repo = PostgresProjectNetworkRepository(self.session_factory)
        project = ProjectService(project_repo, environment_repo).create_project("Joinup")
        network_service = ProjectNetworkService(network_repo, project_repo, environment_repo)

        network = network_service.create_network(
            project.id,
            name="Joinup",
            docker_name="joinup",
        )
        updated = network_service.update_network(
            project.id,
            network.id,
            name="Joinup Internal",
            docker_name="joinup-internal",
        )
        reloaded = network_repo.get_network(network.id)

        self.assertEqual(updated.driver, "bridge")
        self.assertEqual(reloaded.name, "Joinup Internal")
        self.assertEqual(reloaded.docker_name, "joinup-internal")
        self.assertEqual(
            [item.id for item in network_service.list_networks(project.id)],
            [network.id],
        )

    async def test_deployment_repositories_persist_project_service_and_steps(self) -> None:
        from app.deployments.repositories import (
            PostgresDeploymentRepository,
            PostgresProjectNetworkRepository,
            PostgresProjectRepository,
            PostgresProjectEnvironmentRepository,
            PostgresServiceEnvironmentRepository,
            PostgresServiceRepository,
        )
        from app.deployments.runner import DockerDeploymentRunner
        from app.deployments.services import DeploymentService, ProjectService, ServiceService
        from app.image_registries import ImageRegistryService
        from app.image_registries.repositories import PostgresImageRegistryRepository

        project_repo = PostgresProjectRepository(self.session_factory)
        environment_repo = PostgresProjectEnvironmentRepository(self.session_factory)
        network_repo = PostgresProjectNetworkRepository(self.session_factory)
        service_repo = PostgresServiceRepository(self.session_factory)
        service_environment_repo = PostgresServiceEnvironmentRepository(self.session_factory)
        deployment_repo = PostgresDeploymentRepository(self.session_factory)
        image_registry_service = ImageRegistryService(
            PostgresImageRegistryRepository(self.session_factory),
            client_factory=lambda registry: HealthyRegistryClient(),
        )
        registry = image_registry_service.create_registry(
            "Example",
            "generic",
            "registry.example.com",
        )
        namespace = image_registry_service.create_namespace(registry.id, "billing")
        image_repository = image_registry_service.create_repository(namespace.id, "api")
        project_service = ProjectService(project_repo, environment_repo)
        service_service = ServiceService(
            service_repo,
            project_repo,
            environment_repo,
            service_environment_repo,
            agent_exists=lambda agent_id: agent_id == "agent-1",
            image_registry_service=image_registry_service,
            network_repository=network_repo,
        )
        runner = DockerDeploymentRunner(
            FakeRuntimeOperationExecutor(
                [
                    runtime_result(details={"imageId": "sha256:pull"}),
                    runtime_result(details={"exists": False}),
                    runtime_result(details={"containerId": "new-id", "state": "running"}),
                    runtime_result(details={"running": True}),
                ]
            )
        )
        deployment_service = DeploymentService(
            deployment_repo,
            service_repo,
            service_environment_repo,
            project_repo,
            runner,
            agent_online=lambda agent_id: agent_id == "agent-1",
            image_registry_service=image_registry_service,
        )

        project = project_service.create_project("Billing")
        service = service_service.create_service(
            project_id=project.id,
            name="api",
            default_agent_id="agent-1",
            container_name="billing-api",
            image_repository_id=image_repository.id,
            default_git_branch="release/2026.06",
            dockerfile_path="docker/api.Dockerfile",
            ports=["8080:80"],
            memory_limit_mb=256,
            cpu_limit=0.75,
        )

        deployment = deployment_service.start_deployment(project.id, service.id, "dev", "20260618")
        deployment = await deployment_service.run_deployment_job(deployment.id)
        reloaded = deployment_repo.get_deployment(deployment.id)

        self.assertEqual(reloaded.status, "Succeeded")
        self.assertEqual(reloaded.environment_name, "dev")
        self.assertEqual(reloaded.container_name, "billing_dev_billing_api")
        self.assertEqual(reloaded.steps[0].name, "Pull image")
        reloaded_service = service_repo.get_service(service.id)
        self.assertEqual(reloaded_service.ports, ["8080:80"])
        self.assertEqual(reloaded_service.network_ids, [])
        self.assertEqual(reloaded_service.memory_limit_mb, 256)
        self.assertEqual(reloaded_service.cpu_limit, 0.75)
        self.assertEqual(reloaded_service.default_git_branch, "release/2026.06")
        self.assertEqual(reloaded_service.dockerfile_path, "docker/api.Dockerfile")

    def test_database_init_adds_service_build_default_columns(self) -> None:
        from sqlalchemy import create_engine, inspect, text

        from app.db.session import ensure_build_columns

        engine = create_engine("sqlite:///:memory:", future=True)
        with engine.begin() as connection:
            connection.execute(
                text(
                    "CREATE TABLE services ("
                    "id VARCHAR(64) PRIMARY KEY, "
                    "name VARCHAR(100) NOT NULL"
                    ")"
                )
            )
            connection.execute(
                text(
                    "CREATE TABLE image_builds ("
                    "id VARCHAR(64) PRIMARY KEY"
                    ")"
                )
            )
            connection.execute(
                text(
                    "CREATE TABLE deployment_steps ("
                    "id VARCHAR(64) PRIMARY KEY"
                    ")"
                )
            )

        ensure_build_columns(engine)

        columns = {item["name"] for item in inspect(engine).get_columns("services")}
        self.assertIn("default_git_branch", columns)
        self.assertIn("dockerfile_path", columns)
        self.assertIn("multi_platform_build_enabled", columns)
        self.assertIn("build_platforms", columns)
        self.assertIn("build_timeout_minutes", columns)
        self.assertIn("github_webhook_enabled", columns)
        self.assertIn("github_webhook_secret", columns)

        build_columns = {item["name"] for item in inspect(engine).get_columns("image_builds")}
        self.assertIn("multi_platform_build_enabled", build_columns)
        self.assertIn("build_platforms", build_columns)
        self.assertIn("build_timeout_minutes", build_columns)
        self.assertIn("build_number", build_columns)
        self.assertIn("commit_sha", build_columns)
        self.assertIn("trigger_type", build_columns)
        self.assertIn("trigger_ref", build_columns)
        self.assertIn("trigger_payload", build_columns)

        deployment_step_columns = {
            item["name"] for item in inspect(engine).get_columns("deployment_steps")
        }
        self.assertIn("operation_id", deployment_step_columns)
        self.assertIn("operation_type", deployment_step_columns)
        self.assertIn("operation_spec", deployment_step_columns)
        self.assertIn("result_code", deployment_step_columns)
        self.assertIn("result_message", deployment_step_columns)
        self.assertIn("result_details", deployment_step_columns)

    async def test_image_build_repository_persists_build_and_steps(self) -> None:
        from app.deployments.domain import CommandExecutionResult
        from app.deployments.repositories import (
            PostgresImageBuildRepository,
            PostgresProjectNetworkRepository,
            PostgresProjectRepository,
            PostgresProjectEnvironmentRepository,
            PostgresServiceEnvironmentRepository,
            PostgresServiceRepository,
        )
        from app.deployments.runner import DockerImageBuildRunner
        from app.deployments.services import ImageBuildService, ProjectService, ServiceService
        from app.image_registries import ImageRegistryService
        from app.image_registries.repositories import PostgresImageRegistryRepository

        project_repo = PostgresProjectRepository(self.session_factory)
        environment_repo = PostgresProjectEnvironmentRepository(self.session_factory)
        network_repo = PostgresProjectNetworkRepository(self.session_factory)
        service_repo = PostgresServiceRepository(self.session_factory)
        service_environment_repo = PostgresServiceEnvironmentRepository(self.session_factory)
        build_repo = PostgresImageBuildRepository(self.session_factory)
        image_registry_service = ImageRegistryService(
            PostgresImageRegistryRepository(self.session_factory),
            client_factory=lambda registry: HealthyRegistryClient(),
        )
        registry = image_registry_service.create_registry(
            "Example",
            "generic",
            "registry.example.com",
        )
        namespace = image_registry_service.create_namespace(registry.id, "billing")
        image_repository = image_registry_service.create_repository(namespace.id, "api")
        project_service = ProjectService(project_repo, environment_repo)
        service_service = ServiceService(
            service_repo,
            project_repo,
            environment_repo,
            service_environment_repo,
            agent_exists=lambda agent_id: agent_id == "agent-1",
            image_registry_service=image_registry_service,
            network_repository=network_repo,
        )
        build_service = ImageBuildService(
            build_repo,
            service_repo,
            project_repo,
            DockerImageBuildRunner(
                FakeCommandExecutor(
                    [
                        CommandExecutionResult(0, "", ""),
                        CommandExecutionResult(0, "", ""),
                        CommandExecutionResult(0, "", ""),
                        CommandExecutionResult(0, "", ""),
                        CommandExecutionResult(0, "built\n", ""),
                        CommandExecutionResult(0, "pushed\n", ""),
                    ]
                )
            ),
            agent_online=lambda agent_id: agent_id == "agent-1",
            image_registry_service=image_registry_service,
        )

        project = project_service.create_project("Billing")
        service = service_service.create_service(
            project_id=project.id,
            name="api",
            default_agent_id="agent-1",
            container_name="billing-api",
            image_repository_id=image_repository.id,
            build_enabled=True,
            build_agent_id="agent-1",
            git_repository="git@example.com:billing/api.git",
            build_context_dir=".",
        )

        build = build_service.start_build(project.id, service.id, "main", "20260621")
        build = await build_service.run_build_job(build.id)
        reloaded = build_repo.get_build(build.id)

        self.assertEqual(reloaded.status, "Succeeded")
        self.assertEqual(reloaded.resolved_image, "registry.example.com/billing/api:20260621")
        self.assertEqual(reloaded.steps[-1].name, "Push image")
        self.assertEqual(reloaded.steps[-1].stdout, "pushed\n")

    def test_image_build_trigger_metadata_round_trips(self) -> None:
        from app.deployments.repositories import (
            PostgresImageBuildRepository,
            PostgresProjectEnvironmentRepository,
            PostgresProjectNetworkRepository,
            PostgresProjectRepository,
            PostgresServiceEnvironmentRepository,
            PostgresServiceRepository,
        )
        from app.deployments.services import ProjectService, ServiceService
        from app.image_registries import ImageRegistryService
        from app.image_registries.repositories import PostgresImageRegistryRepository

        project_repo = PostgresProjectRepository(self.session_factory)
        environment_repo = PostgresProjectEnvironmentRepository(self.session_factory)
        network_repo = PostgresProjectNetworkRepository(self.session_factory)
        service_repo = PostgresServiceRepository(self.session_factory)
        service_environment_repo = PostgresServiceEnvironmentRepository(self.session_factory)
        build_repo = PostgresImageBuildRepository(self.session_factory)
        image_registry_service = ImageRegistryService(
            PostgresImageRegistryRepository(self.session_factory),
            client_factory=lambda registry: HealthyRegistryClient(),
        )
        registry = image_registry_service.create_registry("Example", "generic", "registry.example.com")
        namespace = image_registry_service.create_namespace(registry.id, "billing")
        image_repository = image_registry_service.create_repository(namespace.id, "api")
        project = ProjectService(project_repo, environment_repo).create_project("Billing")
        service = ServiceService(
            service_repo,
            project_repo,
            environment_repo,
            service_environment_repo,
            agent_exists=lambda agent_id: agent_id == "agent-1",
            image_registry_service=image_registry_service,
            network_repository=network_repo,
        ).create_service(
            project_id=project.id,
            name="api",
            default_agent_id="agent-1",
            container_name="billing-api",
            image_repository_id=image_repository.id,
        )

        build = build_repo.create_build(
            project_id=project.id,
            service_id=service.id,
            agent_id="agent-1",
            git_repository="git@github.com:org/api.git",
            git_branch="main",
            build_context_dir=".",
            image_tag="api-7-a1b2c3d",
            resolved_image="registry.example.com/billing/api:api-7-a1b2c3d",
            build_number=7,
            commit_sha="a1b2c3d4e5f6",
            trigger_type="GithubWebhook",
            trigger_ref="refs/heads/main",
            trigger_payload={"delivery_id": "delivery-1", "event": "push"},
            status="Succeeded",
        )

        reloaded = build_repo.get_build(build.id)

        self.assertEqual(reloaded.build_number, 7)
        self.assertEqual(reloaded.commit_sha, "a1b2c3d4e5f6")
        self.assertEqual(reloaded.trigger_type, "GithubWebhook")
        self.assertEqual(reloaded.trigger_ref, "refs/heads/main")
        self.assertEqual(reloaded.trigger_payload["delivery_id"], "delivery-1")

    def test_updating_service_preserves_deployment_and_image_build_history(self) -> None:
        from sqlalchemy import create_engine, event
        from sqlalchemy.orm import sessionmaker

        from app.db.schema import metadata
        from app.deployments.repositories import (
            PostgresDeploymentRepository,
            PostgresImageBuildRepository,
            PostgresProjectNetworkRepository,
            PostgresProjectRepository,
            PostgresProjectEnvironmentRepository,
            PostgresServiceEnvironmentRepository,
            PostgresServiceRepository,
        )
        from app.deployments.services import ProjectService, ServiceService
        from app.image_registries import ImageRegistryService
        from app.image_registries.repositories import PostgresImageRegistryRepository

        engine = create_engine("sqlite:///:memory:", future=True)

        @event.listens_for(engine, "connect")
        def enable_foreign_keys(dbapi_connection, _connection_record) -> None:
            dbapi_connection.execute("PRAGMA foreign_keys=ON")

        metadata.create_all(engine)
        session_factory = sessionmaker(bind=engine, future=True)
        project_repo = PostgresProjectRepository(session_factory)
        environment_repo = PostgresProjectEnvironmentRepository(session_factory)
        network_repo = PostgresProjectNetworkRepository(session_factory)
        service_repo = PostgresServiceRepository(session_factory)
        service_environment_repo = PostgresServiceEnvironmentRepository(session_factory)
        deployment_repo = PostgresDeploymentRepository(session_factory)
        build_repo = PostgresImageBuildRepository(session_factory)
        image_registry_service = ImageRegistryService(
            PostgresImageRegistryRepository(session_factory),
            client_factory=lambda registry: HealthyRegistryClient(),
        )
        registry = image_registry_service.create_registry(
            "Example",
            "generic",
            "registry.example.com",
        )
        namespace = image_registry_service.create_namespace(registry.id, "billing")
        image_repository = image_registry_service.create_repository(namespace.id, "api")
        project_service = ProjectService(project_repo, environment_repo)
        service_service = ServiceService(
            service_repo,
            project_repo,
            environment_repo,
            service_environment_repo,
            agent_exists=lambda agent_id: agent_id == "agent-1",
            image_registry_service=image_registry_service,
            network_repository=network_repo,
        )
        project = project_service.create_project("Billing")
        service = service_service.create_service(
            project_id=project.id,
            name="api",
            default_agent_id="agent-1",
            container_name="billing-api",
            image_repository_id=image_repository.id,
        )
        deployment = deployment_repo.create_deployment(
            project_id=project.id,
            service_id=service.id,
            environment_name="dev",
            target_agent_id="agent-1",
            container_name=service.container_name,
            image_tag="20260624",
            resolved_image=f"{image_repository.full_name}:20260624",
            status="Succeeded",
        )
        build = build_repo.create_build(
            project_id=project.id,
            service_id=service.id,
            agent_id="agent-1",
            git_repository="git@example.com:billing/api.git",
            git_branch="main",
            build_context_dir=".",
            image_tag="20260624",
            resolved_image=f"{image_repository.full_name}:20260624",
            status="Succeeded",
        )

        original_created_at = service.created_at
        updated = service_service.update_service(project.id, service.id, name="billing-api")

        self.assertEqual(updated.created_at.replace(tzinfo=timezone.utc), original_created_at)
        self.assertIsNotNone(deployment_repo.get_deployment(deployment.id))
        self.assertIsNotNone(build_repo.get_build(build.id))


class DeploymentStepRuntimeFieldsTests(unittest.TestCase):
    def setUp(self) -> None:
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        from app.db.schema import metadata
        from app.deployments.repositories import PostgresDeploymentRepository

        self.engine = create_engine("sqlite:///:memory:", future=True)
        metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine, future=True)
        self.repository = PostgresDeploymentRepository(self.session_factory)

    def test_deployment_step_persists_runtime_operation_fields(self) -> None:
        from app.deployments.domain import DeploymentStep

        deployment = self.repository.create_deployment(
            project_id="project-1",
            service_id="service-1",
            environment_name="dev",
            target_agent_id="agent-1",
            container_name="billing-api",
            image_tag="20260628",
            resolved_image="registry.example.com/billing/api:20260628",
            status="Running",
        )
        deployment.steps.append(
            DeploymentStep(
                id="step-1",
                deployment_id=deployment.id,
                name="Pull image",
                status="Succeeded",
                operation_id="op-1",
                operation_type="image.pull",
                operation_spec={"image": "registry.example.com/billing/api:20260628"},
                result_code="OK",
                result_message="",
                result_details={"imageId": "sha256:abc"},
            )
        )

        self.repository.save_deployment(deployment)
        reloaded = self.repository.get_deployment(deployment.id)

        self.assertEqual(reloaded.steps[0].operation_id, "op-1")
        self.assertEqual(reloaded.steps[0].operation_type, "image.pull")
        self.assertEqual(
            reloaded.steps[0].operation_spec,
            {"image": "registry.example.com/billing/api:20260628"},
        )
        self.assertEqual(reloaded.steps[0].result_code, "OK")
        self.assertEqual(reloaded.steps[0].result_details, {"imageId": "sha256:abc"})


class FakeCommandExecutor:
    def __init__(self, results):
        self.results = list(results)

    async def execute(self, agent_id: str, command: str, timeout_seconds: int = 30):
        if not self.results:
            raise AssertionError(f"unexpected command for {agent_id}: {command}")
        return self.results.pop(0)


class FakeRuntimeOperationExecutor:
    def __init__(self, results):
        self.results = list(results)
        self.acks = []

    async def execute(
        self,
        *,
        agent_id: str,
        operation_id: str,
        deployment_id: str,
        step_id: str,
        step_name: str,
        operation_type: str,
        spec: dict,
        timeout_seconds: int,
    ):
        if not self.results:
            raise AssertionError(f"unexpected runtime operation for {agent_id}: {operation_type}")
        return self.results.pop(0)

    async def ack(self, result):
        self.acks.append(result)


def runtime_result(
    *,
    agent_id: str = "agent-1",
    status: str = "Succeeded",
    code: str = "OK",
    message: str = "",
    details: dict | None = None,
):
    from app.schemas.ws import RuntimeOperationResultPayload

    return RuntimeOperationResultPayload(
        operationId="op-1",
        deploymentId="dep-1",
        stepId="step-1",
        agentId=agent_id,
        status=status,
        code=code,
        message=message,
        details=details or {},
        startedAt=1780000000100,
        finishedAt=1780000000200,
        sentAt=1780000000210,
    )
