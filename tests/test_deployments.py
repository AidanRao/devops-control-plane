from __future__ import annotations

import asyncio
import unittest
from datetime import datetime, timedelta, timezone


class HealthyRegistryClient:
    def check_namespace(self, registry, namespace) -> None:
        return None

    def check_repository(self, registry, namespace, repository) -> None:
        return None


class ContainerResourceHistoryStoreTests(unittest.IsolatedAsyncioTestCase):
    async def test_store_prunes_samples_older_than_six_hours(self) -> None:
        from app.deployments.containers import (
            ContainerResourceHistorySample,
            InMemoryContainerResourceHistoryStore,
        )

        now = datetime(2026, 6, 23, 12, 0, tzinfo=timezone.utc)
        store = InMemoryContainerResourceHistoryStore()

        await store.append(
            "agent-1",
            "billing-api",
            ContainerResourceHistorySample(
                sampled_at=now - timedelta(hours=6, minutes=1),
                cpu_percent=5.0,
                memory_usage="64MiB",
                memory_limit="1GiB",
                memory_percent=6.25,
            ),
            now=now,
        )
        await store.append(
            "agent-1",
            "billing-api",
            ContainerResourceHistorySample(
                sampled_at=now - timedelta(hours=5, minutes=59),
                cpu_percent=10.0,
                memory_usage="128MiB",
                memory_limit="1GiB",
                memory_percent=12.5,
                disk_read_bytes=1024,
                disk_write_bytes=2048,
                network_rx_bytes=512,
                network_tx_bytes=256,
            ),
            now=now,
        )

        history = await store.list("agent-1", "billing-api", now=now)

        self.assertEqual(len(history.items), 1)
        self.assertEqual(history.items[0].cpu_percent, 10.0)
        self.assertEqual(history.items[0].disk_read_bytes, 1024)
        self.assertEqual(history.items[0].disk_write_bytes, 2048)
        self.assertEqual(history.items[0].network_rx_bytes, 512)
        self.assertEqual(history.items[0].network_tx_bytes, 256)
        self.assertEqual(history.agent_id, "agent-1")
        self.assertEqual(history.container_name, "billing-api")

    async def test_store_keeps_recent_samples_denser_than_old_samples(self) -> None:
        from app.deployments.containers import (
            ContainerResourceHistorySample,
            InMemoryContainerResourceHistoryStore,
        )

        now = datetime(2026, 6, 23, 12, 0, tzinfo=timezone.utc)
        store = InMemoryContainerResourceHistoryStore()

        for index in range(6):
            sampled_at = now - timedelta(minutes=2, seconds=(5 - index) * 10)
            await store.append(
                "agent-1",
                "billing-api",
                ContainerResourceHistorySample(
                    sampled_at=sampled_at,
                    cpu_percent=float(index),
                    memory_usage=f"{index}MiB",
                    memory_limit="1GiB",
                    memory_percent=float(index),
                ),
                now=now,
            )

        for index in range(6):
            sampled_at = now - timedelta(hours=2, seconds=(5 - index) * 60)
            await store.append(
                "agent-1",
                "billing-api",
                ContainerResourceHistorySample(
                    sampled_at=sampled_at,
                    cpu_percent=100.0 + index,
                    memory_usage=f"{100 + index}MiB",
                    memory_limit="1GiB",
                    memory_percent=50.0,
                ),
                now=now,
            )

        history = await store.list("agent-1", "billing-api", now=now)
        recent = [item for item in history.items if now - item.sampled_at <= timedelta(minutes=15)]
        old = [
            item
            for item in history.items
            if timedelta(hours=1) < now - item.sampled_at <= timedelta(hours=6)
        ]

        self.assertGreaterEqual(len(recent), 2)
        self.assertEqual(len(old), 1)
        self.assertEqual(old[0].cpu_percent, 105.0)
        self.assertEqual(history.items, sorted(history.items, key=lambda item: item.sampled_at))


class DeploymentServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        from app.db.schema import metadata
        from app.deployments.repositories import (
            PostgresDeploymentRepository,
            PostgresImageBuildRepository,
            PostgresProjectEnvironmentRepository,
            PostgresProjectNetworkRepository,
            PostgresProjectRepository,
            PostgresServiceEnvironmentRepository,
            PostgresServiceRepository,
        )
        from app.deployments.runner import DockerDeploymentRunner, DockerImageBuildRunner
        from app.deployments.services import (
            DeploymentService,
            ImageBuildService,
            ProjectEnvironmentService,
            ProjectNetworkService,
            ProjectService,
            ServiceService,
        )
        from app.image_registries import ImageRegistryService
        from app.image_registries.repositories import PostgresImageRegistryRepository

        self.engine = create_engine("sqlite:///:memory:", future=True)
        metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine, future=True)
        self.project_repo = PostgresProjectRepository(self.session_factory)
        self.environment_repo = PostgresProjectEnvironmentRepository(self.session_factory)
        self.network_repo = PostgresProjectNetworkRepository(self.session_factory)
        self.service_repo = PostgresServiceRepository(self.session_factory)
        self.service_environment_repo = PostgresServiceEnvironmentRepository(self.session_factory)
        self.deployment_repo = PostgresDeploymentRepository(self.session_factory)
        self.image_build_repo = PostgresImageBuildRepository(self.session_factory)
        self.image_registry_repo = PostgresImageRegistryRepository(self.session_factory)
        self.image_registry_service = ImageRegistryService(
            self.image_registry_repo,
            client_factory=lambda registry: HealthyRegistryClient(),
        )
        self.image_registry = self.image_registry_service.create_registry(
            "Example",
            "generic",
            "registry.example.com",
        )
        self.image_namespace = self.image_registry_service.create_namespace(
            self.image_registry.id,
            "billing",
        )
        self.image_repository = self.image_registry_service.create_repository(
            self.image_namespace.id,
            "api",
        )
        self.project_service = ProjectService(self.project_repo, self.environment_repo)
        self.network_service = ProjectNetworkService(
            self.network_repo,
            self.project_repo,
            self.environment_repo,
        )
        self.environment_service = ProjectEnvironmentService(
            self.environment_repo,
            self.project_repo,
            on_environment_created=self.network_service.ensure_environment_networks,
        )
        self.service_service = ServiceService(
            self.service_repo,
            self.project_repo,
            self.environment_repo,
            self.service_environment_repo,
            agent_exists=lambda agent_id: agent_id in {"agent-1", "agent-2"},
            image_registry_service=self.image_registry_service,
            network_repository=self.network_repo,
        )
        self.executor = FakeCommandExecutor()
        self.runtime_executor = FakeRuntimeOperationExecutor()
        self.runner = DockerDeploymentRunner(self.runtime_executor)
        self.image_build_runner = DockerImageBuildRunner(self.executor)
        self.deployment_service = DeploymentService(
            self.deployment_repo,
            self.service_repo,
            self.service_environment_repo,
            self.project_repo,
            self.runner,
            agent_online=lambda agent_id: agent_id == "agent-1",
            image_registry_service=self.image_registry_service,
        )
        self.image_build_service = ImageBuildService(
            self.image_build_repo,
            self.service_repo,
            self.project_repo,
            self.image_build_runner,
            agent_online=lambda agent_id: agent_id == "agent-1",
            image_registry_service=self.image_registry_service,
        )

    def make_image_build_service(self, build_number_store):
        from app.deployments.services import ImageBuildService

        return ImageBuildService(
            self.image_build_repo,
            self.service_repo,
            self.project_repo,
            self.image_build_runner,
            agent_online=lambda agent_id: agent_id == "agent-1",
            image_registry_service=self.image_registry_service,
            build_number_store=build_number_store,
        )

    def register_image_repository(self, name: str):
        return self.image_registry_service.create_repository(
            self.image_namespace.id,
            name,
        )

    def test_repository_used_by_service_cannot_be_deleted(self) -> None:
        _, service = self.create_service()

        with self.assertRaisesRegex(
            ValueError,
            f"image repository is used by service: {service.name}",
        ):
            self.image_registry_service.delete_repository(self.image_repository.id)

    def test_in_memory_build_number_store_increments_per_service(self) -> None:
        from app.deployments.redis_store import InMemoryBuildNumberStore

        store = InMemoryBuildNumberStore()

        self.assertEqual(store.next_build_number("service-a", lambda: 0), 1)
        self.assertEqual(store.next_build_number("service-a", lambda: 0), 2)
        self.assertEqual(store.next_build_number("service-b", lambda: 0), 1)

    def test_in_memory_build_number_store_restores_missing_counter(self) -> None:
        from app.deployments.redis_store import InMemoryBuildNumberStore

        store = InMemoryBuildNumberStore()

        self.assertEqual(store.next_build_number("service-a", lambda: 41), 42)
        self.assertEqual(store.next_build_number("service-a", lambda: 99), 43)

    def test_in_memory_delivery_idempotency_rejects_duplicate_delivery(self) -> None:
        from app.deployments.redis_store import InMemoryBuildNumberStore

        store = InMemoryBuildNumberStore()

        self.assertTrue(store.claim_delivery("delivery-1", ttl_seconds=86400))
        self.assertFalse(store.claim_delivery("delivery-1", ttl_seconds=86400))

    def test_service_persists_github_webhook_settings(self) -> None:
        project, service = self.create_buildable_service()

        updated = self.service_service.update_service(
            project.id,
            service.id,
            github_webhook_enabled=True,
            github_webhook_secret="secret-1",
        )

        reloaded = self.service_repo.get_service(service.id)
        self.assertTrue(updated.github_webhook_enabled)
        self.assertEqual(updated.github_webhook_secret, "secret-1")
        self.assertTrue(reloaded.github_webhook_enabled)
        self.assertEqual(reloaded.github_webhook_secret, "secret-1")

    def test_auto_build_generates_service_build_number_tag(self) -> None:
        from app.deployments.redis_store import InMemoryBuildNumberStore

        project, service = self.create_buildable_service()
        image_build_service = self.make_image_build_service(
            build_number_store=InMemoryBuildNumberStore()
        )

        build = image_build_service.start_auto_build_from_commit(
            project.id,
            service.id,
            git_ref="refs/heads/release/2026.06",
            commit_sha="a1b2c3d4e5f6",
            trigger_payload={"delivery_id": "delivery-1"},
        )

        self.assertEqual(build.build_number, 1)
        self.assertEqual(build.image_tag, "1-a1b2c3d")
        self.assertEqual(build.commit_sha, "a1b2c3d4e5f6")
        self.assertEqual(build.trigger_type, "GithubWebhook")
        self.assertEqual(build.trigger_ref, "refs/heads/release/2026.06")

    def test_auto_build_number_restores_from_repository_history(self) -> None:
        from app.deployments.redis_store import InMemoryBuildNumberStore

        project, service = self.create_buildable_service()
        self.image_build_repo.create_build(
            project_id=project.id,
            service_id=service.id,
            agent_id="agent-1",
            git_repository=service.git_repository,
            git_branch="main",
            build_context_dir=".",
            image_tag="api-8-deadbee",
            resolved_image=f"{service.image_repository}:api-8-deadbee",
            build_number=8,
            commit_sha="deadbeef",
            trigger_type="GithubWebhook",
            trigger_ref="refs/heads/main",
            status="Succeeded",
        )
        image_build_service = self.make_image_build_service(
            build_number_store=InMemoryBuildNumberStore()
        )

        build = image_build_service.start_auto_build_from_commit(
            project.id,
            service.id,
            git_ref="refs/heads/release/2026.06",
            commit_sha="a1b2c3d4e5f6",
            trigger_payload={"delivery_id": "delivery-2"},
        )

        self.assertEqual(build.build_number, 9)
        self.assertEqual(build.image_tag, "9-a1b2c3d")

    def test_github_signature_validation_accepts_valid_sha256(self) -> None:
        import hashlib
        import hmac
        from app.deployments.github_webhooks import verify_github_signature

        body = b'{"zen":"ok"}'
        signature = "sha256=" + hmac.new(b"secret", body, hashlib.sha256).hexdigest()

        self.assertTrue(verify_github_signature(body, signature, "secret"))

    def test_repository_identity_normalization_matches_github_forms(self) -> None:
        from app.deployments.github_webhooks import repository_matches

        self.assertTrue(repository_matches("git@github.com:org/api.git", ["org/api"]))
        self.assertTrue(repository_matches("https://github.com/org/api.git", ["org/api"]))
        self.assertTrue(repository_matches("https://github.com/org/api", ["git@github.com:org/api.git"]))
        self.assertFalse(repository_matches("https://github.com/other/api.git", ["org/api"]))

    def test_parse_push_payload_extracts_build_relevant_fields(self) -> None:
        from app.deployments.github_webhooks import parse_github_push

        event = parse_github_push(
            {
                "ref": "refs/heads/main",
                "after": "a1b2c3d4e5f6",
                "repository": {
                    "full_name": "org/api",
                    "clone_url": "https://github.com/org/api.git",
                    "ssh_url": "git@github.com:org/api.git",
                    "html_url": "https://github.com/org/api",
                },
                "sender": {"login": "octocat"},
            },
            delivery_id="delivery-1",
            event_name="push",
        )

        self.assertEqual(event.ref, "refs/heads/main")
        self.assertEqual(event.commit_sha, "a1b2c3d4e5f6")
        self.assertIn("org/api", event.repository_identities)
        self.assertEqual(event.audit_payload["sender_login"], "octocat")

    def test_github_webhook_rejects_bad_signature(self) -> None:
        from app.api.webhook_routes import handle_github_webhook_delivery
        from app.deployments.redis_store import InMemoryBuildNumberStore
        from fastapi import BackgroundTasks, HTTPException

        project, service = self.create_buildable_service()
        service.git_repository = "git@github.com:org/api.git"
        service.github_webhook_enabled = True
        service.github_webhook_secret = "secret"
        self.service_repo.save_service(service)
        build_number_store = InMemoryBuildNumberStore()
        image_build_service = self.make_image_build_service(build_number_store)

        body = (
            b'{"ref":"refs/heads/release/2026.06","after":"a1b2c3d4e5f6",'
            b'"repository":{"full_name":"org/api","ssh_url":"git@github.com:org/api.git"}}'
        )

        with self.assertRaises(HTTPException) as context:
            handle_github_webhook_delivery(
                body=body,
                headers={
                    "X-GitHub-Event": "push",
                    "X-GitHub-Delivery": "delivery-1",
                    "X-Hub-Signature-256": "sha256=bad",
                },
                background_tasks=BackgroundTasks(),
                image_build_service=image_build_service,
                service_repository=self.service_repo,
                build_number_store=build_number_store,
            )

        self.assertEqual(context.exception.status_code, 403)

    def test_github_webhook_queues_matching_default_branch_build(self) -> None:
        import hashlib
        import hmac
        import json

        from app.api.webhook_routes import handle_github_webhook_delivery
        from app.deployments.redis_store import InMemoryBuildNumberStore
        from fastapi import BackgroundTasks

        project, service = self.create_buildable_service()
        service.git_repository = "git@github.com:org/api.git"
        service.github_webhook_enabled = True
        service.github_webhook_secret = "secret"
        self.service_repo.save_service(service)
        build_number_store = InMemoryBuildNumberStore()
        image_build_service = self.make_image_build_service(build_number_store)
        payload = {
            "ref": "refs/heads/release/2026.06",
            "after": "a1b2c3d4e5f6",
            "repository": {
                "full_name": "org/api",
                "clone_url": "https://github.com/org/api.git",
                "ssh_url": "git@github.com:org/api.git",
            },
            "sender": {"login": "octocat"},
        }
        body = json.dumps(payload).encode()
        signature = "sha256=" + hmac.new(b"secret", body, hashlib.sha256).hexdigest()

        response = handle_github_webhook_delivery(
            body=body,
            headers={
                "X-GitHub-Event": "push",
                "X-GitHub-Delivery": "delivery-1",
                "X-Hub-Signature-256": signature,
            },
            background_tasks=BackgroundTasks(),
            image_build_service=image_build_service,
            service_repository=self.service_repo,
            build_number_store=build_number_store,
        )

        self.assertEqual(response["status"], "queued")
        build = self.image_build_repo.get_build(response["queued"][0]["build_id"])
        self.assertEqual(build.image_tag, "1-a1b2c3d")

    def create_service(self):
        project = self.project_service.create_project("Billing", "core billing")
        service = self.service_service.create_service(
            project_id=project.id,
            name="api",
            default_agent_id="agent-1",
            container_name="billing-api",
            image_repository_id=self.image_repository.id,
            ports=["8080:80"],
            env={"APP_ENV": "prod"},
            volumes=["/data/billing:/app/data"],
            network="backend",
            restart_policy="always",
            environment_configs=[
                {"environment_name": "dev", "enabled": True, "agent_id": "agent-1"},
            ],
        )
        return project, service

    def create_networked_service(self):
        project = self.project_service.create_project("Joinup", "joinup services")
        network = self.network_service.create_network(project.id, "Joinup", "joinup")
        service = self.service_service.create_service(
            project_id=project.id,
            name="gateway",
            default_agent_id="agent-1",
            container_name="gateway",
            image_repository_id=self.image_repository.id,
            ports=["8080:8088"],
            network_ids=[network.id],
            restart_policy="always",
            environment_configs=[
                {"environment_name": "dev", "enabled": True, "agent_id": "agent-1"},
            ],
        )
        return project, service

    def create_buildable_service(self):
        project = self.project_service.create_project("Billing Build", "core billing")
        service = self.service_service.create_service(
            project_id=project.id,
            name="api",
            default_agent_id="agent-1",
            container_name="billing-api",
            image_repository_id=self.image_repository.id,
            build_enabled=True,
            build_agent_id="agent-1",
            git_repository="git@example.com:billing/api.git",
            default_git_branch="release/2026.06",
            dockerfile_path="docker/api.Dockerfile",
            build_context_dir="services/api",
            environment_configs=[
                {"environment_name": "dev", "enabled": True, "agent_id": "agent-1"},
            ],
        )
        return project, service

    def make_container_runtime_service(self):
        from app.deployments.containers import ContainerRuntimeService

        return ContainerRuntimeService(
            self.service_repo,
            self.project_repo,
            self.service_environment_repo,
            self.environment_repo,
            self.executor,
            agent_online=lambda agent_id: agent_id == "agent-1",
        )

    def test_project_creation_creates_default_dev_environment_and_slug(self) -> None:
        project = self.project_service.create_project("Billing API", "core billing")

        environments = self.environment_service.list_environments(project.id)

        self.assertEqual(project.slug, "billing-api")
        self.assertEqual([item.name for item in environments], ["dev"])
        self.assertTrue(environments[0].is_default)

    def test_project_environment_name_is_project_unique(self) -> None:
        project = self.project_service.create_project("Billing")
        self.environment_service.create_environment(project.id, "prod")

        with self.assertRaisesRegex(ValueError, "project environment already exists"):
            self.environment_service.create_environment(project.id, "prod")

    def test_create_service_creates_default_environment_config(self) -> None:
        project = self.project_service.create_project("Billing")
        service = self.service_service.create_service(
            project_id=project.id,
            name="api",
            container_name="api",
            image_repository_id=self.image_repository.id,
            ports=["8080:80"],
            env={"APP_ENV": "dev"},
            restart_policy="always",
            environment_configs=[
                {"environment_name": "dev", "enabled": True, "agent_id": "agent-1"},
            ],
        )

        self.assertEqual(service.default_environment_name, "dev")
        self.assertEqual(len(service.environments), 1)
        environment = service.environments[0]
        self.assertEqual(environment.environment_name, "dev")
        self.assertEqual(environment.agent_id, "agent-1")
        self.assertEqual(environment.container_base_name, "api")
        self.assertEqual(environment.container_name, "billing_dev_api")
        self.assertEqual(environment.ports, ["8080:80"])
        self.assertEqual(environment.env, {"APP_ENV": "dev"})

    def test_service_environment_remark_is_persisted_on_update(self) -> None:
        project, service = self.create_service()

        updated = self.service_service.update_environment(
            project.id,
            service.id,
            "dev",
            agent_id="agent-1",
            container_base_name="billing-api",
            ports=["8080:80"],
            env={"APP_ENV": "prod"},
            volumes=["/data/billing:/app/data"],
            network_ids=[],
            memory_limit_mb=1024,
            cpu_limit=2,
            restart_policy="always",
            remark="生产环境",
        )
        reloaded = self.service_service.get_service(project.id, service.id)

        self.assertEqual(updated.remark, "生产环境")
        self.assertIsNotNone(reloaded)
        self.assertEqual(reloaded.environments[0].remark, "生产环境")

    def test_enable_non_default_environment_copies_default_config(self) -> None:
        project, service = self.create_service()
        self.environment_service.create_environment(project.id, "prod")

        prod = self.service_service.enable_environment(project.id, service.id, "prod")

        self.assertEqual(prod.environment_name, "prod")
        self.assertEqual(prod.agent_id, "agent-1")
        self.assertEqual(prod.container_base_name, "billing-api")
        self.assertEqual(prod.container_name, "billing_prod_billing_api")
        self.assertEqual(prod.ports, ["8080:80"])

    def test_create_service_uses_per_environment_agent_configs(self) -> None:
        project = self.project_service.create_project("Billing")
        self.environment_service.create_environment(project.id, "prod")
        self.environment_service.create_environment(project.id, "stage")

        service = self.service_service.create_service(
            project_id=project.id,
            name="api",
            default_agent_id="agent-1",
            container_name="billing-api",
            image_repository_id=self.image_repository.id,
            environment_configs=[
                {"environment_name": "dev", "enabled": True, "agent_id": "agent-1"},
                {"environment_name": "prod", "enabled": True, "agent_id": "agent-2"},
                {"environment_name": "stage", "enabled": False, "agent_id": ""},
            ],
        )

        environments = {
            environment.environment_name: environment
            for environment in service.environments
        }
        self.assertEqual(sorted(environments), ["dev", "prod"])
        self.assertEqual(environments["dev"].agent_id, "agent-1")
        self.assertEqual(environments["prod"].agent_id, "agent-2")
        self.assertEqual(environments["prod"].container_name, "billing_prod_billing_api")

    def test_create_service_requires_enabled_environment_config(self) -> None:
        project = self.project_service.create_project("Billing")

        with self.assertRaisesRegex(ValueError, "at least one service environment is required"):
            self.service_service.create_service(
                project_id=project.id,
                name="api",
                container_name="billing-api",
                image_repository_id=self.image_repository.id,
                environment_configs=[
                    {"environment_name": "dev", "enabled": False, "agent_id": ""},
                ],
            )

    def test_logical_network_creates_environment_networks(self) -> None:
        project = self.project_service.create_project("Billing")
        self.environment_service.create_environment(project.id, "prod")

        networks = self.network_service.create_network(project.id, "backend")

        self.assertEqual(
            [(item.environment_name, item.name, item.docker_name) for item in networks],
            [
                ("dev", "backend", "billing_dev_backend"),
                ("prod", "backend", "billing_prod_backend"),
            ],
        )

    def test_new_environment_gets_existing_logical_networks(self) -> None:
        project = self.project_service.create_project("Billing")
        self.network_service.create_network(project.id, "backend")

        self.environment_service.create_environment(project.id, "prod")

        networks = self.network_service.list_networks(project.id)
        self.assertIn(
            ("prod", "backend", "billing_prod_backend"),
            [(item.environment_name, item.name, item.docker_name) for item in networks],
        )

    def test_deployment_requires_enabled_environment(self) -> None:
        project, service = self.create_service()
        self.environment_service.create_environment(project.id, "prod")

        with self.assertRaisesRegex(ValueError, "service environment is not enabled"):
            self.deployment_service.start_deployment(project.id, service.id, "prod", "v1")

    def test_deployment_uses_service_environment_snapshot(self) -> None:
        project, service = self.create_service()

        deployment = self.deployment_service.start_deployment(project.id, service.id, "dev", "v1")

        self.assertEqual(deployment.environment_name, "dev")
        self.assertEqual(deployment.target_agent_id, "agent-1")
        self.assertEqual(deployment.container_name, "billing_dev_billing_api")
        self.assertEqual(deployment.image_tag, "v1")

    def test_runtime_service_defaults_to_project_default_environment(self) -> None:
        project, service = self.create_service()
        runtime = self.make_container_runtime_service()

        environment = runtime._require_service_environment(project.id, service.id, None)

        self.assertEqual(environment.environment_name, "dev")
        self.assertEqual(environment.container_name, "billing_dev_billing_api")

    def test_runtime_service_rejects_disabled_environment(self) -> None:
        project, service = self.create_service()
        self.environment_service.create_environment(project.id, "prod")
        runtime = self.make_container_runtime_service()

        with self.assertRaisesRegex(ValueError, "service environment is not enabled"):
            runtime._require_service_environment(project.id, service.id, "prod")

    def test_create_deployment_request_requires_environment_name(self) -> None:
        from pydantic import ValidationError

        from app.schemas.rest import CreateDeploymentRequest

        with self.assertRaises(ValidationError):
            CreateDeploymentRequest.model_validate({"image_tag": "v1"})

        request = CreateDeploymentRequest.model_validate(
            {"environment_name": "dev", "image_tag": "v1"}
        )
        self.assertEqual(request.environment_name, "dev")

    def test_project_crud_updates_and_deletes_project(self) -> None:
        project = self.project_service.create_project("Billing", "core billing")

        updated = self.project_service.update_project(project.id, name="Payments")
        listed = self.project_service.list_projects()
        deleted = self.project_service.delete_project(project.id)

        self.assertEqual(updated.name, "Payments")
        self.assertEqual([item.id for item in listed], [project.id])
        self.assertTrue(deleted)
        self.assertIsNone(self.project_service.get_project(project.id))

    def test_project_network_rejects_duplicate_docker_name(self) -> None:
        first = self.project_service.create_project("Joinup")
        second = self.project_service.create_project("Billing")

        self.network_service.create_network(first.id, "Joinup", "joinup")

        with self.assertRaisesRegex(ValueError, "docker network name already exists"):
            self.network_service.create_network(second.id, "Joinup Copy", "joinup")

    def test_service_can_select_multiple_project_networks(self) -> None:
        project = self.project_service.create_project("Joinup")
        public_network = self.network_service.create_network(project.id, "Public", "joinup-public")
        private_network = self.network_service.create_network(project.id, "Private", "joinup-private")

        service = self.service_service.create_service(
            project_id=project.id,
            name="gateway",
            default_agent_id="agent-1",
            container_name="gateway",
            image_repository_id=self.image_repository.id,
            network_ids=[public_network.id, private_network.id],
        )

        self.assertEqual(service.network_ids, [public_network.id, private_network.id])
        self.assertEqual(
            [(network.name, network.docker_name) for network in service.networks],
            [("Public", "joinup-public"), ("Private", "joinup-private")],
        )

    def test_service_rejects_network_from_another_project(self) -> None:
        first = self.project_service.create_project("Joinup")
        second = self.project_service.create_project("Billing")
        network = self.network_service.create_network(first.id, "Joinup", "joinup")

        with self.assertRaisesRegex(ValueError, "project network does not belong to project"):
            self.service_service.create_service(
                project_id=second.id,
                name="api",
                default_agent_id="agent-1",
                container_name="billing-api",
                image_repository_id=self.image_repository.id,
                network_ids=[network.id],
            )

    def test_service_rejects_duplicate_network_ids(self) -> None:
        project = self.project_service.create_project("Joinup")
        network = self.network_service.create_network(project.id, "Joinup", "joinup")

        with self.assertRaisesRegex(ValueError, "duplicate project network"):
            self.service_service.create_service(
                project_id=project.id,
                name="gateway",
                default_agent_id="agent-1",
                container_name="gateway",
                image_repository_id=self.image_repository.id,
                network_ids=[network.id, network.id],
            )

    def test_service_requires_known_default_agent(self) -> None:
        project = self.project_service.create_project("Billing")

        with self.assertRaisesRegex(ValueError, "unknown default agent"):
            self.service_service.create_service(
                project_id=project.id,
                name="api",
                container_name="billing-api",
                image_repository_id=self.image_repository.id,
                environment_configs=[
                    {"environment_name": "dev", "enabled": True, "agent_id": "missing-agent"},
                ],
            )

    def test_service_rejects_missing_image_repository_id(self) -> None:
        project = self.project_service.create_project("Billing")

        with self.assertRaisesRegex(KeyError, "image repository not found"):
            self.service_service.create_service(
                project_id=project.id,
                name="api",
                default_agent_id="agent-1",
                container_name="billing-api",
                image_repository_id="missing",
            )

    def test_service_persists_manual_build_config(self) -> None:
        project = self.project_service.create_project("Billing")

        service = self.service_service.create_service(
            project_id=project.id,
            name="api",
            default_agent_id="agent-1",
            container_name="billing-api",
            image_repository_id=self.image_repository.id,
            build_enabled=True,
            build_agent_id="agent-1",
            git_repository="git@example.com:billing/api.git",
            default_git_branch="release/2026.06",
            dockerfile_path="docker/api.Dockerfile",
            build_context_dir="services/api",
        )
        reloaded = self.service_repo.get_service(service.id)

        self.assertEqual(service.image_repository_id, self.image_repository.id)
        self.assertEqual(service.image_repository, "registry.example.com/billing/api")
        self.assertEqual(reloaded.image_repository_id, self.image_repository.id)
        self.assertEqual(reloaded.image_repository, "")
        self.assertTrue(reloaded.build_enabled)
        self.assertEqual(reloaded.build_agent_id, "agent-1")
        self.assertEqual(reloaded.git_repository, "git@example.com:billing/api.git")
        self.assertEqual(reloaded.default_git_branch, "release/2026.06")
        self.assertEqual(reloaded.dockerfile_path, "docker/api.Dockerfile")
        self.assertEqual(reloaded.build_context_dir, "services/api")

    def test_service_persists_multi_platform_build_settings(self) -> None:
        project = self.project_service.create_project("Billing")
        service = self.service_service.create_service(
            project_id=project.id,
            name="api",
            default_agent_id="agent-1",
            container_name="billing-api",
            image_repository_id=self.image_repository.id,
            build_enabled=True,
            build_agent_id="agent-1",
            git_repository="git@example.com:billing/api.git",
            multi_platform_build_enabled=True,
            build_platforms=["linux/amd64", "linux/arm64"],
            build_timeout_minutes=60,
        )

        reloaded = self.service_repo.get_service(service.id)

        self.assertTrue(reloaded.multi_platform_build_enabled)
        self.assertEqual(reloaded.build_platforms, ["linux/amd64", "linux/arm64"])
        self.assertEqual(reloaded.build_timeout_minutes, 60)

    def test_service_rejects_invalid_build_settings(self) -> None:
        project = self.project_service.create_project("Billing")
        base = dict(
            project_id=project.id,
            name="api",
            default_agent_id="agent-1",
            container_name="billing-api",
            image_repository_id=self.image_repository.id,
            build_enabled=True,
            build_agent_id="agent-1",
            git_repository="git@example.com:billing/api.git",
        )

        with self.assertRaisesRegex(ValueError, "at least one build platform"):
            self.service_service.create_service(
                **base,
                multi_platform_build_enabled=True,
                build_platforms=[],
            )
        with self.assertRaisesRegex(ValueError, "unsupported build platform"):
            self.service_service.create_service(
                **base,
                multi_platform_build_enabled=True,
                build_platforms=["linux/riscv64"],
            )
        with self.assertRaisesRegex(ValueError, "between 1 and 60"):
            self.service_service.create_service(**base, build_timeout_minutes=61)

    def test_service_build_defaults_are_backwards_compatible(self) -> None:
        _, service = self.create_service()

        self.assertEqual(service.default_git_branch, "main")
        self.assertEqual(service.dockerfile_path, "Dockerfile")

    def test_service_build_setting_defaults_are_backwards_compatible(self) -> None:
        _, service = self.create_service()

        self.assertFalse(service.multi_platform_build_enabled)
        self.assertEqual(service.build_platforms, [])
        self.assertEqual(service.build_timeout_minutes, 10)

    def test_service_reads_lists_and_updates_registered_image_repository(self) -> None:
        project, service = self.create_service()
        replacement = self.register_image_repository("worker")

        updated = self.service_service.update_service(
            project.id,
            service.id,
            image_repository_id=replacement.id,
        )
        fetched = self.service_service.get_service(project.id, service.id)
        listed = self.service_service.list_services(project.id)

        self.assertEqual(updated.image_repository, "registry.example.com/billing/worker")
        self.assertEqual(fetched.image_repository, "registry.example.com/billing/worker")
        self.assertEqual(listed[0].image_repository, "registry.example.com/billing/worker")
        self.assertEqual(self.service_repo.get_service(service.id).image_repository, "")

    def test_service_update_rejects_missing_image_repository_id(self) -> None:
        project, service = self.create_service()

        with self.assertRaisesRegex(KeyError, "image repository not found"):
            self.service_service.update_service(
                project.id,
                service.id,
                image_repository_id="missing",
            )

    async def test_image_build_requires_enabled_config_and_rejects_full_tag(self) -> None:
        project, service = self.create_service()

        with self.assertRaisesRegex(ValueError, "image build is not enabled"):
            self.image_build_service.start_build(project.id, service.id, "main", "20260621")

        project, service = self.create_buildable_service()
        with self.assertRaisesRegex(ValueError, "image tag must not include"):
            self.image_build_service.start_build(
                project.id,
                service.id,
                "main",
                "registry.example.com/billing/api:latest",
            )

    async def test_image_build_lists_remote_git_branches_from_build_agent(self) -> None:
        project, service = self.create_buildable_service()
        self.executor.results = [
            FakeCommandResult(
                0,
                "\n".join(
                    [
                        "abc123\trefs/heads/main",
                        "def456\trefs/heads/release/2026.06",
                        "ignored\trefs/tags/v1.0.0",
                    ]
                ),
                "",
            )
        ]

        branches = await self.image_build_service.list_remote_branches(project.id, service.id)

        self.assertEqual([branch.name for branch in branches], ["main", "release/2026.06"])
        self.assertEqual([branch.commit_sha for branch in branches], ["abc123", "def456"])
        self.assertEqual([branch.short_commit for branch in branches], ["abc123", "def456"])
        self.assertEqual(
            self.executor.commands,
            ["git ls-remote --heads git@example.com:billing/api.git"],
        )

    def test_image_build_branches_response_accepts_domain_branch_objects(self) -> None:
        from app.deployments.domain import ImageBuildBranch
        from app.schemas.rest import ImageBuildBranchesResponse

        response = ImageBuildBranchesResponse(
            items=[
                ImageBuildBranch(
                    name="main",
                    commit_sha="5b71117234567890",
                    short_commit="5b71117",
                )
            ]
        )

        self.assertEqual(response.items[0].name, "main")
        self.assertEqual(response.items[0].commit_sha, "5b71117234567890")

    def test_manual_image_build_can_auto_generate_tag_from_commit(self) -> None:
        from app.deployments.redis_store import InMemoryBuildNumberStore

        project, service = self.create_buildable_service()
        image_build_service = self.make_image_build_service(
            build_number_store=InMemoryBuildNumberStore()
        )

        build = image_build_service.start_build(
            project.id,
            service.id,
            git_branch="main",
            image_tag="",
            tag_mode="Auto",
            commit_sha="5b71117234567890",
        )

        self.assertEqual(build.build_number, 1)
        self.assertEqual(build.image_tag, "1-5b71117")
        self.assertEqual(build.commit_sha, "5b71117234567890")
        self.assertEqual(build.trigger_type, "Manual")
        self.assertEqual(build.trigger_ref, "main")

    async def test_successful_image_build_records_git_docker_and_push_steps(self) -> None:
        project, service = self.create_buildable_service()
        self.image_registry_service.update_namespace(
            self.image_namespace.id,
            self.image_registry.id,
            "billing",
            username="robot$user",
            password="top-secret",
            api_client_id="client-id",
            api_client_secret="client-secret",
        )
        self.executor.results = [
            FakeCommandResult(0, "", ""),
            FakeCommandResult(0, "", ""),
            FakeCommandResult(0, "", ""),
            FakeCommandResult(0, "", ""),
            FakeCommandResult(0, "login succeeded\n", ""),
            FakeCommandResult(0, "built\n", ""),
            FakeCommandResult(0, "pushed\n", ""),
        ]

        build = self.image_build_service.start_build(
            project.id,
            service.id,
            git_branch="release/2026.06",
            image_tag="20260621",
        )
        self.assertEqual(build.status, "Running")
        self.assertEqual(self.executor.commands, [])

        build = await self.image_build_service.run_build_job(build.id)

        self.assertEqual(build.status, "Succeeded")
        self.assertEqual(
            [step.name for step in build.steps],
            [
                "Prepare workspace",
                "Sync repository",
                "Checkout branch",
                "Pull branch",
                "Docker login",
                "Build image",
                "Push image",
            ],
        )
        self.assertEqual(build.resolved_image, "registry.example.com/billing/api:20260621")
        self.assertIn("git clone", self.executor.commands[1])
        self.assertIn("release/2026.06", self.executor.commands[2])
        self.assertIn("docker login registry.example.com", self.executor.commands[4])
        self.assertIn("--password-stdin", self.executor.commands[4])
        self.assertIn("top-secret", self.executor.commands[4])
        self.assertNotIn("client-id", self.executor.commands[4])
        self.assertNotIn("client-secret", self.executor.commands[4])
        self.assertEqual(build.steps[4].command, "docker login registry.example.com --username robot$user --password-stdin")
        self.assertNotIn("top-secret", build.steps[4].command)
        self.assertNotIn("client-id", build.steps[4].command)
        self.assertNotIn("client-secret", build.steps[4].command)
        self.assertEqual(
            self.executor.commands[5],
            "cd $HOME/.devops-control-plane/builds/"
            f"{service.id}/repo && docker build -f docker/api.Dockerfile -t "
            "registry.example.com/billing/api:20260621 "
            "--label devops-control-plane.git.branch=release/2026.06 "
            '--label devops-control-plane.git.commit="$(git rev-parse HEAD)" '
            '--label devops-control-plane.git.commit_info="$(git log -1 --pretty=%s)" '
            "--label org.opencontainers.image.revision=\"$(git rev-parse HEAD)\" "
            "services/api",
        )
        self.assertEqual(
            self.executor.commands[6],
            "docker push registry.example.com/billing/api:20260621",
        )

    async def test_image_build_quotes_dockerfile_path(self) -> None:
        project, service = self.create_buildable_service()
        service.dockerfile_path = "docker files/API.Dockerfile"
        self.service_repo.save_service(service)
        self.executor.results = [FakeCommandResult(0, "", "")] * 6

        build = self.image_build_service.start_build(
            project.id,
            service.id,
            git_branch="main",
            image_tag="latest",
        )
        await self.image_build_service.run_build_job(build.id)

        self.assertIn(
            "-f 'docker files/API.Dockerfile'",
            self.executor.commands[4],
        )

    async def test_multi_platform_build_uses_buildx_push_and_timeout(self) -> None:
        project, service = self.create_buildable_service()
        self.image_registry_service.update_namespace(
            self.image_namespace.id,
            self.image_registry.id,
            "billing",
            username="robot$user",
            password="top-secret",
            api_client_id="client-id",
            api_client_secret="client-secret",
        )
        service.multi_platform_build_enabled = True
        service.build_platforms = ["linux/amd64", "linux/arm64"]
        service.build_timeout_minutes = 12
        self.service_repo.save_service(service)
        self.executor.results = [FakeCommandResult(0, "", "")] * 6

        build = self.image_build_service.start_build(
            project.id, service.id, "main", "multi"
        )
        self.assertTrue(build.multi_platform_build_enabled)
        self.assertEqual(build.build_platforms, ["linux/amd64", "linux/arm64"])
        self.assertEqual(build.build_timeout_minutes, 12)

        build = await self.image_build_service.run_build_job(build.id)

        self.assertEqual(build.status, "Succeeded")
        self.assertIn(
            "docker buildx build --platform linux/amd64,linux/arm64",
            self.executor.commands[5],
        )
        self.assertIn("docker login registry.example.com", self.executor.commands[4])
        self.assertIn("top-secret", self.executor.commands[4])
        self.assertEqual(build.steps[4].command, "docker login registry.example.com --username robot$user --password-stdin")
        self.assertNotIn("top-secret", build.steps[4].command)
        self.assertIn("--label devops-control-plane.git.branch=main", self.executor.commands[5])
        self.assertIn('--label devops-control-plane.git.commit="$(git rev-parse HEAD)"', self.executor.commands[5])
        self.assertIn("--push", self.executor.commands[5])
        self.assertEqual(build.steps[-1].name, "Push image")
        self.assertEqual(build.steps[-1].status, "Skipped")
        self.assertEqual(self.executor.timeouts[5], 12 * 60)

    async def test_single_platform_build_uses_configured_timeout(self) -> None:
        project, service = self.create_buildable_service()
        service.build_timeout_minutes = 7
        self.service_repo.save_service(service)
        self.executor.results = [FakeCommandResult(0, "", "")] * 6

        build = self.image_build_service.start_build(
            project.id, service.id, "main", "single"
        )
        await self.image_build_service.run_build_job(build.id)

        self.assertIn("docker build -f", self.executor.commands[4])
        self.assertEqual(self.executor.timeouts[4], 7 * 60)

    async def test_failed_image_build_stops_later_steps(self) -> None:
        project, service = self.create_buildable_service()
        self.executor.results = [
            FakeCommandResult(0, "", ""),
            FakeCommandResult(1, "", "clone failed\n"),
        ]

        build = self.image_build_service.start_build(project.id, service.id, "main", "bad")
        self.assertEqual(build.status, "Running")
        self.assertEqual(self.executor.commands, [])

        build = await self.image_build_service.run_build_job(build.id)

        self.assertEqual(build.status, "Failed")
        self.assertEqual([step.name for step in build.steps], ["Prepare workspace", "Sync repository"])
        self.assertEqual(build.steps[-1].stderr, "clone failed\n")

    async def test_running_image_build_persists_current_step_for_polling(self) -> None:
        from app.deployments.runner import DockerImageBuildRunner
        from app.deployments.services import ImageBuildService

        project, service = self.create_buildable_service()
        executor = BlockingCommandExecutor(FakeCommandResult(0, "", ""))
        runner = DockerImageBuildRunner(executor)
        image_build_service = ImageBuildService(
            self.image_build_repo,
            self.service_repo,
            self.project_repo,
            runner,
            agent_online=lambda agent_id: agent_id == "agent-1",
            image_registry_service=self.image_registry_service,
        )
        build = image_build_service.start_build(project.id, service.id, "main", "20260621")

        job = asyncio.create_task(image_build_service.run_build_job(build.id))
        await executor.started.wait()

        reloaded = image_build_service.get_build(build.id)
        self.assertEqual(reloaded.status, "Running")
        self.assertEqual([(step.name, step.status) for step in reloaded.steps], [("Prepare workspace", "Running")])

        executor.release.set()
        await job

    def test_image_build_history_defaults_to_first_ten_newest_records(self) -> None:
        project, service = self.create_buildable_service()
        base = datetime(2026, 6, 23, 12, 0, tzinfo=timezone.utc)

        for index in range(12):
            build = self.image_build_repo.create_build(
                project_id=project.id,
                service_id=service.id,
                agent_id="agent-1",
                git_repository=service.git_repository,
                git_branch="main",
                build_context_dir=service.build_context_dir,
                image_tag=f"20260623-{index:02d}",
                resolved_image=f"{service.image_repository}:20260623-{index:02d}",
                status="Succeeded",
            )
            build.created_at = base + timedelta(minutes=index)
            self.image_build_repo.save_build(build)

        first_page = self.image_build_service.list_builds(project.id, service.id)
        second_page = self.image_build_service.list_builds(project.id, service.id, page=2, page_size=5)

        self.assertEqual(first_page.total, 12)
        self.assertEqual(first_page.page, 1)
        self.assertEqual(first_page.page_size, 10)
        self.assertEqual(
            [item.image_tag for item in first_page.items],
            [
                "20260623-11",
                "20260623-10",
                "20260623-09",
                "20260623-08",
                "20260623-07",
                "20260623-06",
                "20260623-05",
                "20260623-04",
                "20260623-03",
                "20260623-02",
            ],
        )
        self.assertEqual(
            [item.image_tag for item in second_page.items],
            ["20260623-06", "20260623-05", "20260623-04", "20260623-03", "20260623-02"],
        )

    def test_parse_single_container_compose_file_into_service_payload(self) -> None:
        from app.deployments.services import parse_compose_service_config

        payload = parse_compose_service_config(
            """
services:
  test-case-generate:
    build: .
    image: registry.example.com/billing/api:latest
    container_name: test-case-generate
    ports:
      - "8010:80"
    volumes:
      - uniportal_storage:/data/uniportal
      - ./backend/data:/app/data
      - ./backend/config.json:/app/config.json:ro
    environment:
      - UNIPORTAL_STORAGE_PATH=/data/uniportal
      - UNIPORTAL_SYNC_INTERVAL_SECONDS=10
      - DATA_DIR=/app/data
    restart: unless-stopped

volumes:
  uniportal_storage:
    external: true
    name: ${UNIPORTAL_VOLUME_NAME:-uniportal_storage}
""",
            self.image_registry_service,
        )

        self.assertEqual(payload["name"], "test-case-generate")
        self.assertEqual(payload["container_name"], "test-case-generate")
        self.assertEqual(payload["image_repository_id"], self.image_repository.id)
        self.assertEqual(payload["ports"], ["8010:80"])
        self.assertEqual(
            payload["volumes"],
            [
                "uniportal_storage:/data/uniportal",
                "./backend/data:/app/data",
                "./backend/config.json:/app/config.json:ro",
            ],
        )
        self.assertEqual(
            payload["env"],
            {
                "UNIPORTAL_STORAGE_PATH": "/data/uniportal",
                "UNIPORTAL_SYNC_INTERVAL_SECONDS": "10",
                "DATA_DIR": "/app/data",
            },
        )
        self.assertEqual(payload["restart_policy"], "unless-stopped")

    def test_parse_compose_file_rejects_multiple_services(self) -> None:
        from app.deployments.services import parse_compose_service_config

        with self.assertRaisesRegex(ValueError, "exactly one service"):
            parse_compose_service_config(
                """
services:
  api:
    image: registry.example.com/billing/api
  worker:
    image: registry.example.com/billing/api
"""
                ,
                self.image_registry_service,
            )

    def test_parse_compose_file_rejects_unregistered_image_repository(self) -> None:
        from app.deployments.services import parse_compose_service_config

        with self.assertRaisesRegex(ValueError, "image repository is not registered"):
            parse_compose_service_config(
                """
services:
  api:
    image: registry.example.com/billing/missing:latest
""",
                self.image_registry_service,
            )

    async def test_deployment_resolves_image_and_rejects_full_image_reference(self) -> None:
        project, service = self.create_service()
        self.executor.results = [
            FakeCommandResult(0, "pulled\n", ""),
            FakeCommandResult(1, "", "not found\n"),
            FakeCommandResult(0, "new-id\n", ""),
            FakeCommandResult(0, "true\n", ""),
        ]

        deployment = self.deployment_service.start_deployment(
            project.id,
            service.id,
            "dev",
            image_tag="202606171200",
        )
        self.assertEqual(deployment.status, "Running")
        self.assertEqual(self.executor.commands, [])

        self.assertEqual(
            deployment.resolved_image,
            "registry.example.com/billing/api:202606171200",
        )
        with self.assertRaisesRegex(ValueError, "image tag must not include"):
            self.deployment_service.start_deployment(
                project.id,
                service.id,
                "dev",
                image_tag="registry.example.com/billing/api:latest",
            )

    async def test_running_deployment_locks_same_agent_and_container(self) -> None:
        project, service = self.create_service()
        self.deployment_repo.create_deployment(
            project_id=project.id,
            service_id=service.id,
            environment_name="dev",
            target_agent_id="agent-1",
            container_name="billing_dev_billing_api",
            image_tag="old",
            resolved_image="registry.example.com/billing/api:old",
            status="Running",
        )

        with self.assertRaisesRegex(ValueError, "deployment already running"):
            self.deployment_service.start_deployment(project.id, service.id, "dev", "new")

    async def test_successful_deployment_records_docker_steps_and_skips_empty_health_check(self):
        project, service = self.create_service()
        self.image_registry_service.update_namespace(
            self.image_namespace.id,
            self.image_registry.id,
            "billing",
            username="robot$user",
            password="top-secret",
            api_client_id="client-id",
            api_client_secret="client-secret",
        )
        self.runtime_executor.results = [
            runtime_result(details={"imageId": "sha256:pull"}),
            runtime_result(details={"exists": False}),
            runtime_result(details={"containerId": "new-id", "state": "running"}),
            runtime_result(details={"running": True}),
        ]

        deployment = self.deployment_service.start_deployment(
            project.id,
            service.id,
            "dev",
            image_tag="202606171200",
        )
        self.assertEqual(deployment.status, "Running")
        self.assertEqual(self.executor.commands, [])

        deployment = await self.deployment_service.run_deployment_job(deployment.id)

        self.assertEqual(deployment.status, "Succeeded")
        self.assertEqual([step.name for step in deployment.steps], [
            "Pull image",
            "Ensure Docker network",
            "Inspect old container",
            "Stop old container",
            "Remove old container",
            "Run new container",
            "Verify container running",
            "HTTP health check",
        ])
        self.assertEqual(deployment.steps[1].status, "Skipped")
        self.assertEqual(deployment.steps[3].status, "Skipped")
        self.assertEqual(deployment.steps[-1].status, "Skipped")
        self.assertEqual(
            [operation["operation_type"] for operation in self.runtime_executor.operations],
            [
                "image.pull",
                "container.inspect",
                "container.run",
                "container.verifyRunning",
            ],
        )
        self.assertEqual(len(self.runtime_executor.acks), len(self.runtime_executor.operations))
        self.assertEqual(deployment.steps[0].operation_type, "image.pull")
        self.assertEqual(deployment.steps[0].result_code, "OK")
        self.assertEqual(
            self.runtime_executor.operations[0]["spec"]["registryAuth"],
            {
                "registryUrl": "registry.example.com",
                "username": "robot$user",
                "password": "top-secret",
            },
        )
        self.assertNotIn(
            "client-id",
            str(self.runtime_executor.operations[0]["spec"]["registryAuth"]),
        )
        self.assertNotIn(
            "client-secret",
            str(self.runtime_executor.operations[0]["spec"]["registryAuth"]),
        )
        self.assertEqual(
            deployment.steps[0].operation_spec["registryAuth"],
            {
                "registryUrl": "registry.example.com",
                "username": "robot$user",
                "password": "***",
            },
        )
        self.assertEqual(deployment.steps[5].operation_type, "container.run")
        self.assertEqual(
            self.runtime_executor.operations[2]["spec"]["image"],
            "registry.example.com/billing/api:202606171200",
        )

    async def test_deployment_creates_missing_project_network_before_replacing_container(self):
        project, service = self.create_networked_service()
        self.runtime_executor.results = [
            runtime_result(details={"imageId": "sha256:pull"}),
            runtime_result(details={"networkId": "network-1", "created": True}),
            runtime_result(details={"exists": False}),
            runtime_result(details={"containerId": "new-id", "state": "running"}),
            runtime_result(details={"running": True}),
        ]

        deployment = self.deployment_service.start_deployment(project.id, service.id, "dev", "latest")
        deployment = await self.deployment_service.run_deployment_job(deployment.id)

        self.assertEqual(deployment.status, "Succeeded")
        self.assertEqual([step.name for step in deployment.steps[:3]], [
            "Pull image",
            "Ensure Docker network: joinup",
            "Inspect old container",
        ])
        self.assertEqual(deployment.steps[1].operation_type, "network.ensure")
        self.assertEqual(
            deployment.steps[1].operation_spec,
            {"name": "joinup", "driver": "bridge"},
        )
        self.assertEqual(
            self.runtime_executor.operations[3]["spec"]["networks"],
            ["joinup"],
        )

    async def test_deployment_connects_additional_project_networks_and_resource_limits(self):
        project = self.project_service.create_project("Joinup")
        public_network = self.network_service.create_network(project.id, "Public", "joinup-public")
        private_network = self.network_service.create_network(project.id, "Private", "joinup-private")
        service = self.service_service.create_service(
            project_id=project.id,
            name="gateway",
            default_agent_id="agent-1",
            container_name="gateway",
            image_repository_id=self.image_repository.id,
            network_ids=[public_network.id, private_network.id],
            memory_limit_mb=512,
            cpu_limit=1.5,
        )
        self.runtime_executor.results = [
            runtime_result(details={"imageId": "sha256:pull"}),
            runtime_result(details={"networkId": "public", "created": False}),
            runtime_result(details={"networkId": "private", "created": False}),
            runtime_result(details={"exists": False}),
            runtime_result(details={"containerId": "new-id", "state": "running"}),
            runtime_result(details={"connected": True}),
            runtime_result(details={"running": True}),
        ]

        deployment = self.deployment_service.start_deployment(project.id, service.id, "dev", "latest")
        deployment = await self.deployment_service.run_deployment_job(deployment.id)

        self.assertEqual(deployment.status, "Succeeded")
        self.assertEqual([step.name for step in deployment.steps], [
            "Pull image",
            "Ensure Docker network: joinup-public",
            "Ensure Docker network: joinup-private",
            "Inspect old container",
            "Stop old container",
            "Remove old container",
            "Run new container",
            "Connect Docker network: joinup-private",
            "Verify container running",
            "HTTP health check",
        ])
        run_operation = self.runtime_executor.operations[4]
        self.assertEqual(run_operation["operation_type"], "container.run")
        self.assertEqual(run_operation["spec"]["networks"], ["joinup-public"])
        self.assertEqual(run_operation["spec"]["resources"]["memoryLimitMb"], 512)
        self.assertEqual(run_operation["spec"]["resources"]["cpuLimit"], 1.5)
        self.assertEqual(
            self.runtime_executor.operations[5]["spec"],
            {"networkName": "joinup-private", "containerName": "joinup_dev_gateway"},
        )

    async def test_deployment_port_spec_uses_published_and_container_ports(self):
        project = self.project_service.create_project("Billing")
        service = self.service_service.create_service(
            project_id=project.id,
            name="api",
            default_agent_id="agent-1",
            container_name="billing-api",
            image_repository_id=self.image_repository.id,
            ports=["127.0.0.1:8080:80/udp"],
        )
        self.runtime_executor.results = [
            runtime_result(details={"imageId": "sha256:pull"}),
            runtime_result(details={"exists": False}),
            runtime_result(details={"containerId": "new-id", "state": "running"}),
            runtime_result(details={"running": True}),
        ]

        deployment = self.deployment_service.start_deployment(project.id, service.id, "dev", "latest")
        deployment = await self.deployment_service.run_deployment_job(deployment.id)

        self.assertEqual(deployment.status, "Succeeded")
        self.assertEqual(
            self.runtime_executor.operations[2]["spec"]["ports"],
            [{"hostPort": 8080, "containerPort": 80, "protocol": "udp"}],
        )

    async def test_runtime_operation_ack_failure_does_not_fail_deployment(self):
        project, service = self.create_service()
        self.runtime_executor.fail_ack = True
        self.runtime_executor.results = [
            runtime_result(details={"imageId": "sha256:pull"}),
            runtime_result(details={"exists": False}),
            runtime_result(details={"containerId": "new-id", "state": "running"}),
            runtime_result(details={"running": True}),
        ]

        deployment = self.deployment_service.start_deployment(project.id, service.id, "dev", "latest")
        with self.assertLogs("app.deployments.runner", level="ERROR") as logs:
            deployment = await self.deployment_service.run_deployment_job(deployment.id)

        self.assertEqual(deployment.status, "Succeeded")
        self.assertEqual(len(self.runtime_executor.acks), 0)
        self.assertIn("failed to send runtime operation ack", logs.output[0])

    async def test_network_failure_does_not_remove_old_container(self):
        project, service = self.create_networked_service()
        self.runtime_executor.results = [
            runtime_result(details={"imageId": "sha256:pull"}),
            runtime_result(
                status="Failed",
                code="NETWORK_ENSURE_FAILED",
                message="permission denied",
            ),
        ]

        deployment = self.deployment_service.start_deployment(project.id, service.id, "dev", "latest")
        deployment = await self.deployment_service.run_deployment_job(deployment.id)

        self.assertEqual(deployment.status, "Failed")
        self.assertEqual([step.name for step in deployment.steps], [
            "Pull image",
            "Ensure Docker network: joinup",
        ])
        self.assertEqual(
            [operation["operation_type"] for operation in self.runtime_executor.operations],
            ["image.pull", "network.ensure"],
        )

    async def test_failed_docker_step_marks_deployment_failed(self):
        project, service = self.create_service()
        self.runtime_executor.results = [
            runtime_result(
                status="Failed",
                code="IMAGE_PULL_FAILED",
                message="pull failed",
            )
        ]

        deployment = self.deployment_service.start_deployment(project.id, service.id, "dev", "bad")
        self.assertEqual(deployment.status, "Running")
        self.assertEqual(self.executor.commands, [])

        deployment = await self.deployment_service.run_deployment_job(deployment.id)

        self.assertEqual(deployment.status, "Failed")
        self.assertEqual(deployment.steps[0].status, "Failed")
        self.assertEqual(deployment.steps[0].result_code, "IMAGE_PULL_FAILED")
        self.assertEqual(deployment.steps[0].result_message, "pull failed")
        self.assertEqual(deployment.steps[0].stderr, "pull failed")

    async def test_http_health_check_failure_marks_deployment_failed(self):
        project = self.project_service.create_project("Billing")
        service = self.service_service.create_service(
            project_id=project.id,
            name="api",
            default_agent_id="agent-1",
            container_name="billing-api",
            image_repository_id=self.image_repository.id,
            health_check_port=8080,
            health_check_path="/health",
            health_check_retries=2,
        )
        self.runtime_executor.results = [
            runtime_result(details={"imageId": "sha256:pull"}),
            runtime_result(details={"exists": False}),
            runtime_result(details={"containerId": "new-id", "state": "running"}),
            runtime_result(details={"running": True}),
            runtime_result(
                status="Failed",
                code="HEALTH_CHECK_FAILED",
                message="500",
                details={"attempts": 2, "lastError": "500"},
            ),
        ]

        deployment = self.deployment_service.start_deployment(project.id, service.id, "dev", "bad")
        self.assertEqual(deployment.status, "Running")
        self.assertEqual(self.executor.commands, [])

        deployment = await self.deployment_service.run_deployment_job(deployment.id)

        self.assertEqual(deployment.status, "Failed")
        self.assertEqual(deployment.steps[-1].name, "HTTP health check")
        self.assertEqual(deployment.steps[-1].status, "Failed")
        self.assertEqual(deployment.steps[-1].operation_type, "health.httpCheck")
        self.assertEqual(
            deployment.steps[-1].operation_spec,
            {
                "containerName": "billing_dev_billing_api",
                "url": "http://127.0.0.1:8080/health",
                "timeoutSeconds": 5,
                "intervalSeconds": 2,
                "retries": 2,
            },
        )

    async def test_http_health_check_runs_inside_container(self):
        project = self.project_service.create_project("Billing")
        service = self.service_service.create_service(
            project_id=project.id,
            name="api",
            default_agent_id="agent-1",
            container_name="billing-api",
            image_repository_id=self.image_repository.id,
            health_check_port=9000,
            health_check_path="ready",
        )
        self.runtime_executor.results = [
            runtime_result(details={"imageId": "sha256:pull"}),
            runtime_result(details={"exists": False}),
            runtime_result(details={"containerId": "new-id", "state": "running"}),
            runtime_result(details={"running": True}),
            runtime_result(details={"attempts": 1, "statusCode": 200}),
        ]

        deployment = self.deployment_service.start_deployment(project.id, service.id, "dev", "good")
        self.assertEqual(deployment.status, "Running")
        self.assertEqual(self.executor.commands, [])

        deployment = await self.deployment_service.run_deployment_job(deployment.id)

        self.assertEqual(deployment.status, "Succeeded")
        self.assertEqual(deployment.steps[-1].name, "HTTP health check")
        self.assertEqual(deployment.steps[-1].status, "Succeeded")
        self.assertEqual(deployment.steps[-1].operation_type, "health.httpCheck")
        self.assertEqual(
            deployment.steps[-1].operation_spec["url"],
            "http://127.0.0.1:9000/ready",
        )

    async def test_container_status_collects_inspect_and_stats_without_logs(self):
        from app.deployments.containers import ContainerRuntimeService

        project, service = self.create_service()
        self.executor.results = [
            FakeCommandResult(
                0,
                '{"State":{"Status":"running","Running":true,"StartedAt":"2026-06-18T01:02:03Z",'
                '"FinishedAt":"0001-01-01T00:00:00Z","RestartCount":2},'
                '"Config":{"Image":"registry.example.com/billing/api:20260618",'
                '"Entrypoint":["./start.sh"],"Cmd":["--port","8080"],'
                '"Env":["APP_ENV=prod","FEATURE_FLAG=true"],'
                '"Labels":{"devops-control-plane.git.branch":"main",'
                '"devops-control-plane.git.commit":"7e74ebc9a1",'
                '"devops-control-plane.git.commit_info":"feat:添加项目列表的缩放和滑动动画效果"}},'
                '"NetworkSettings":{"Ports":{"80/tcp":[{"HostIp":"0.0.0.0","HostPort":"8080"}],'
                '"443/tcp":null}}}\n',
                "",
            ),
            FakeCommandResult(
                0,
                '{"CPUPerc":"12.50%","MemUsage":"128MiB / 1GiB","MemPerc":"12.50%",'
                '"BlockIO":"976.6kB / 4.74MB","NetIO":"872B / 126B"}\n',
                "",
            ),
        ]
        runtime = ContainerRuntimeService(
            self.service_repo,
            self.project_repo,
            self.service_environment_repo,
            self.environment_repo,
            self.executor,
            agent_online=lambda agent_id: agent_id == "agent-1",
        )

        status = await runtime.get_status(project.id, service.id)

        self.assertTrue(status.exists)
        self.assertTrue(status.running)
        self.assertEqual(status.status, "running")
        self.assertEqual(status.image, "registry.example.com/billing/api:20260618")
        self.assertEqual(status.command, "./start.sh --port 8080")
        self.assertEqual(status.image_build.git_branch, "main")
        self.assertEqual(status.image_build.commit_sha, "7e74ebc9a1")
        self.assertEqual(status.image_build.commit_info, "feat:添加项目列表的缩放和滑动动画效果")
        self.assertEqual(status.restart_count, 2)
        self.assertEqual(status.env["FEATURE_FLAG"], "true")
        self.assertEqual(status.ports[0].private_port, "80")
        self.assertEqual(status.ports[0].public_port, "8080")
        self.assertFalse(hasattr(status, "logs"))
        self.assertIsNotNone(status.resources)
        self.assertEqual(status.resources.cpu_percent, 12.5)
        self.assertEqual(status.resources.cpu_limit, 2)
        self.assertEqual(status.resources.memory_usage, "128MiB")
        self.assertEqual(status.resources.memory_limit, "1GiB")
        self.assertEqual(status.resources.memory_percent, 12.5)
        self.assertEqual(status.resources.disk_read_bytes, 976600)
        self.assertEqual(status.resources.disk_write_bytes, 4740000)
        self.assertEqual(status.resources.network_rx_bytes, 872)
        self.assertEqual(status.resources.network_tx_bytes, 126)
        self.assertEqual(self.executor.commands[0], "docker inspect --format '{{json .}}' billing_dev_billing_api")
        self.assertEqual(self.executor.commands[1], "docker stats --no-stream --format '{{json .}}' billing_dev_billing_api")

    async def test_container_resource_parser_reads_disk_and_network_io(self):
        from app.deployments.containers import ContainerRuntimeService

        self.executor.results = [
            FakeCommandResult(
                0,
                '{"CPUPerc":"7.25%","MemUsage":"64MiB / 512MiB","MemPerc":"12.50%",'
                '"BlockIO":"1.5MB / 2kB","NetIO":"3kB / 4B"}\n',
                "",
            )
        ]
        runtime = ContainerRuntimeService(
            self.service_repo,
            self.project_repo,
            self.service_environment_repo,
            self.environment_repo,
            self.executor,
            agent_online=lambda agent_id: True,
        )

        resources = await runtime._read_resources("agent-1", "billing_dev_billing_api")

        self.assertIsNotNone(resources)
        assert resources is not None
        self.assertEqual(resources.cpu_percent, 7.25)
        self.assertEqual(resources.memory_usage, "64MiB")
        self.assertEqual(resources.memory_limit, "512MiB")
        self.assertEqual(resources.memory_percent, 12.5)
        self.assertEqual(resources.disk_read_bytes, 1500000)
        self.assertEqual(resources.disk_write_bytes, 2000)
        self.assertEqual(resources.network_rx_bytes, 3000)
        self.assertEqual(resources.network_tx_bytes, 4)

    async def test_resource_sampler_stores_running_container_stats(self):
        from app.deployments.containers import (
            ContainerRuntimeService,
            InMemoryContainerResourceHistoryStore,
        )

        project, service = self.create_service()
        now = datetime(2026, 6, 23, 12, 0, tzinfo=timezone.utc)
        self.executor.results = [
            FakeCommandResult(
                0,
                '{"State":{"Status":"running","Running":true},'
                '"Config":{"Image":"registry.example.com/billing/api:20260623"},'
                '"NetworkSettings":{"Ports":{}}}\n',
                "",
            ),
            FakeCommandResult(
                0,
                '{"CPUPerc":"22.25%","MemUsage":"256MiB / 2GiB","MemPerc":"12.50%",'
                '"BlockIO":"1.25MB / 512kB","NetIO":"2.5kB / 1kB"}\n',
                "",
            ),
        ]
        history_store = InMemoryContainerResourceHistoryStore()
        runtime = ContainerRuntimeService(
            self.service_repo,
            self.project_repo,
            self.service_environment_repo,
            self.environment_repo,
            self.executor,
            agent_online=lambda agent_id: agent_id == "agent-1",
            history_store=history_store,
            now=lambda: now,
        )

        await runtime.sample_all_running_containers()
        history = await runtime.get_resource_history(project.id, service.id)

        self.assertEqual(history.agent_id, "agent-1")
        self.assertEqual(history.container_name, "billing_dev_billing_api")
        self.assertEqual(len(history.items), 1)
        self.assertEqual(history.items[0].sampled_at, now)
        self.assertEqual(history.items[0].cpu_percent, 22.25)
        self.assertEqual(history.items[0].memory_usage, "256MiB")
        self.assertEqual(history.items[0].memory_limit, "2GiB")
        self.assertEqual(history.items[0].memory_percent, 12.5)
        self.assertEqual(history.items[0].disk_read_bytes, 1250000)
        self.assertEqual(history.items[0].disk_write_bytes, 512000)
        self.assertEqual(history.items[0].network_rx_bytes, 2500)
        self.assertEqual(history.items[0].network_tx_bytes, 1000)

    async def test_resource_sampler_continues_after_missing_container(self):
        from app.deployments.containers import (
            ContainerRuntimeService,
            InMemoryContainerResourceHistoryStore,
        )

        project = self.project_service.create_project("Billing")
        self.service_service.create_service(
            project_id=project.id,
            name="missing",
            default_agent_id="agent-1",
            container_name="missing-api",
            image_repository_id=self.register_image_repository("missing").id,
        )
        good = self.service_service.create_service(
            project_id=project.id,
            name="good",
            default_agent_id="agent-1",
            container_name="good-api",
            image_repository_id=self.register_image_repository("good").id,
        )
        self.executor.results = [
            FakeCommandResult(1, "", "No such container\n"),
            FakeCommandResult(
                0,
                '{"State":{"Status":"running","Running":true},'
                '"Config":{"Image":"registry.example.com/billing/good:20260623"},'
                '"NetworkSettings":{"Ports":{}}}\n',
                "",
            ),
            FakeCommandResult(
                0,
                '{"CPUPerc":"3.00%","MemUsage":"64MiB / 1GiB","MemPerc":"6.25%"}\n',
                "",
            ),
        ]
        history_store = InMemoryContainerResourceHistoryStore()
        runtime = ContainerRuntimeService(
            self.service_repo,
            self.project_repo,
            self.service_environment_repo,
            self.environment_repo,
            self.executor,
            agent_online=lambda agent_id: agent_id == "agent-1",
            history_store=history_store,
            now=lambda: datetime(2026, 6, 23, 12, 0, tzinfo=timezone.utc),
        )

        await runtime.sample_all_running_containers()
        history = await runtime.get_resource_history(project.id, good.id)

        self.assertEqual(len(history.items), 1)
        self.assertEqual(history.items[0].cpu_percent, 3.0)
        self.assertEqual(
            self.executor.commands,
            [
                "docker inspect --format '{{json .}}' billing_dev_missing_api",
                "docker inspect --format '{{json .}}' billing_dev_good_api",
                "docker stats --no-stream --format '{{json .}}' billing_dev_good_api",
            ],
        )

    async def test_resource_sampler_lifecycle_starts_once_and_stops(self):
        from app.deployments.containers import ContainerRuntimeService

        runtime = ContainerRuntimeService(
            self.service_repo,
            self.project_repo,
            self.service_environment_repo,
            self.environment_repo,
            self.executor,
            agent_online=lambda agent_id: False,
            sampler_interval_seconds=3600,
        )

        runtime.start_resource_history_sampler()
        first_task = runtime._sampler_task
        runtime.start_resource_history_sampler()

        self.assertIs(runtime._sampler_task, first_task)
        self.assertIsNotNone(first_task)
        self.assertFalse(first_task.done())

        await runtime.stop_resource_history_sampler()

        self.assertIsNone(runtime._sampler_task)
        self.assertTrue(first_task.cancelled())

    async def test_container_resource_history_view_maps_domain_history(self):
        from app.api.routes import _container_resource_history_view
        from app.deployments.containers import (
            ContainerResourceHistory,
            ContainerResourceHistorySample,
        )

        sampled_at = datetime(2026, 6, 23, 12, 0, tzinfo=timezone.utc)
        view = _container_resource_history_view(
            ContainerResourceHistory(
                agent_id="agent-1",
                container_name="billing-api",
                items=[
                    ContainerResourceHistorySample(
                        sampled_at=sampled_at,
                        cpu_percent=12.5,
                        memory_usage="128MiB",
                        memory_limit="1GiB",
                        memory_percent=12.5,
                        disk_read_bytes=1024,
                        disk_write_bytes=2048,
                        network_rx_bytes=4096,
                        network_tx_bytes=8192,
                    )
                ],
            )
        )

        self.assertEqual(view.agent_id, "agent-1")
        self.assertEqual(view.container_name, "billing-api")
        self.assertEqual(view.items[0].sampled_at, sampled_at)
        self.assertEqual(view.items[0].cpu_percent, 12.5)
        self.assertEqual(view.items[0].disk_read_bytes, 1024)
        self.assertEqual(view.items[0].disk_write_bytes, 2048)
        self.assertEqual(view.items[0].network_rx_bytes, 4096)
        self.assertEqual(view.items[0].network_tx_bytes, 8192)

    async def test_container_logs_reads_logs_with_dedicated_call(self):
        from app.deployments.containers import ContainerRuntimeService

        project, service = self.create_service()
        self.executor.results = [FakeCommandResult(0, "ready\n", "warning\n")]
        runtime = ContainerRuntimeService(
            self.service_repo,
            self.project_repo,
            self.service_environment_repo,
            self.environment_repo,
            self.executor,
            agent_online=lambda agent_id: agent_id == "agent-1",
        )

        logs = await runtime.get_logs(project.id, service.id)

        self.assertEqual(logs.agent_id, "agent-1")
        self.assertEqual(logs.container_name, "billing_dev_billing_api")
        self.assertEqual(logs.logs, "ready\nwarning\n")
        self.assertEqual(self.executor.commands, ["docker logs --tail 200 --timestamps billing_dev_billing_api"])

    async def test_container_status_returns_not_found_without_stats(self):
        from app.deployments.containers import ContainerRuntimeService

        project, service = self.create_service()
        self.executor.results = [FakeCommandResult(1, "", "No such container\n")]
        runtime = ContainerRuntimeService(
            self.service_repo,
            self.project_repo,
            self.service_environment_repo,
            self.environment_repo,
            self.executor,
            agent_online=lambda agent_id: agent_id == "agent-1",
        )

        status = await runtime.get_status(project.id, service.id)

        self.assertFalse(status.exists)
        self.assertFalse(status.running)
        self.assertEqual(status.status, "NotFound")
        self.assertEqual(len(self.executor.commands), 1)

    async def test_container_start_stop_and_restart_run_against_default_agent(self):
        from app.deployments.containers import ContainerRuntimeService

        project, service = self.create_service()
        self.executor.results = [
            FakeCommandResult(0, "billing-api\n", ""),
            FakeCommandResult(0, "billing-api\n", ""),
            FakeCommandResult(0, "billing-api\n", ""),
        ]
        runtime = ContainerRuntimeService(
            self.service_repo,
            self.project_repo,
            self.service_environment_repo,
            self.environment_repo,
            self.executor,
            agent_online=lambda agent_id: agent_id == "agent-1",
        )

        started = await runtime.start(project.id, service.id)
        stopped = await runtime.stop(project.id, service.id)
        restarted = await runtime.restart(project.id, service.id)

        self.assertEqual(started.action, "start")
        self.assertEqual(stopped.action, "stop")
        self.assertEqual(restarted.action, "restart")
        self.assertEqual(
            self.executor.commands,
            [
                "docker start billing_dev_billing_api",
                "docker stop billing_dev_billing_api",
                "docker restart billing_dev_billing_api",
            ],
        )

    async def test_container_delete_force_removes_container_against_default_agent(self):
        from app.deployments.containers import ContainerRuntimeService

        project, service = self.create_service()
        self.executor.results = [FakeCommandResult(0, "billing-api\n", "")]
        runtime = ContainerRuntimeService(
            self.service_repo,
            self.project_repo,
            self.service_environment_repo,
            self.environment_repo,
            self.executor,
            agent_online=lambda agent_id: agent_id == "agent-1",
        )

        deleted = await runtime.delete(project.id, service.id)

        self.assertEqual(deleted.action, "delete")
        self.assertEqual(deleted.agent_id, "agent-1")
        self.assertEqual(deleted.container_name, "billing_dev_billing_api")
        self.assertTrue(deleted.ok)
        self.assertEqual(deleted.message, "billing-api")
        self.assertEqual(self.executor.commands, ["docker rm -f billing_dev_billing_api"])


class DeploymentWiringTests(unittest.TestCase):
    def test_deployment_runner_uses_runtime_operation_service(self) -> None:
        from app.deployments.wiring import deployment_runner
        from app.services.runtime_operations import runtime_operation_service

        self.assertIs(deployment_runner.executor, runtime_operation_service)


class FakeCommandResult:
    def __init__(self, exit_code: int, stdout: str, stderr: str) -> None:
        self.exit_code = exit_code
        self.stdout = stdout
        self.stderr = stderr


class FakeCommandExecutor:
    def __init__(self) -> None:
        self.results: list[FakeCommandResult] = []
        self.commands: list[str] = []
        self.timeouts: list[int] = []

    async def execute(
        self,
        agent_id: str,
        command: str,
        timeout_seconds: int = 30,
    ) -> FakeCommandResult:
        self.commands.append(command)
        self.timeouts.append(timeout_seconds)
        if not self.results:
            raise AssertionError(f"unexpected command for {agent_id}: {command}")
        return self.results.pop(0)


class FakeRuntimeOperationExecutor:
    def __init__(self) -> None:
        self.operations: list[dict] = []
        self.results: list[object] = []
        self.acks: list[object] = []
        self.fail_ack = False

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
        self.operations.append(
            {
                "agent_id": agent_id,
                "operation_id": operation_id,
                "deployment_id": deployment_id,
                "step_id": step_id,
                "step_name": step_name,
                "operation_type": operation_type,
                "spec": spec,
                "timeout_seconds": timeout_seconds,
            }
        )
        if not self.results:
            raise AssertionError(f"unexpected runtime operation: {operation_type}")
        return self.results.pop(0)

    async def ack(self, result) -> None:
        if self.fail_ack:
            raise RuntimeError("ack failed")
        self.acks.append(result)


def runtime_result(
    *,
    operation_id: str = "",
    deployment_id: str = "",
    step_id: str = "",
    agent_id: str = "agent-1",
    status: str = "Succeeded",
    code: str = "OK",
    message: str = "",
    details: dict | None = None,
):
    from app.schemas.ws import RuntimeOperationResultPayload

    return RuntimeOperationResultPayload(
        operationId=operation_id,
        deploymentId=deployment_id,
        stepId=step_id,
        agentId=agent_id,
        status=status,
        code=code,
        message=message,
        details=details or {},
        startedAt=1780000000100,
        finishedAt=1780000000200,
        sentAt=1780000000210,
    )


class BlockingCommandExecutor:
    def __init__(self, result: FakeCommandResult) -> None:
        self.result = result
        self.commands: list[str] = []
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def execute(
        self,
        agent_id: str,
        command: str,
        timeout_seconds: int = 30,
    ) -> FakeCommandResult:
        self.commands.append(command)
        self.started.set()
        await self.release.wait()
        return self.result


async def _no_sleep(_seconds: float) -> None:
    return None
