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
        from app.modules.container_runtime.service import (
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
        from app.modules.container_runtime.service import (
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

        from app.infrastructure.database.base import metadata
        from app.modules.deployments.repository import PostgresDeploymentRepository
        from app.modules.image_builds.repository import PostgresImageBuildRepository
        from app.modules.projects.repository import (
            PostgresProjectEnvironmentRepository,
            PostgresProjectNetworkRepository,
            PostgresProjectRepository,
        )
        from app.modules.services.repository import (
            PostgresServiceEnvironmentRepository,
            PostgresServiceRepository,
        )
        from app.modules.deployments.runner import DockerDeploymentRunner
        from app.modules.deployments.service import DeploymentService
        from app.modules.image_builds.runner import DockerImageBuildRunner
        from app.modules.image_builds.service import ImageBuildService
        from app.modules.projects.service import (
            ProjectEnvironmentService,
            ProjectNetworkService,
            ProjectService,
        )
        from app.modules.services.service import ServiceService
        from app.modules.image_registries.repository import PostgresImageRegistryRepository
        from app.modules.image_registries.service import ImageRegistryService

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
        from app.modules.image_builds.service import ImageBuildService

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
        from app.infrastructure.redis import InMemoryBuildNumberStore

        store = InMemoryBuildNumberStore()

        self.assertEqual(store.next_build_number("service-a", lambda: 0), 1)
        self.assertEqual(store.next_build_number("service-a", lambda: 0), 2)
        self.assertEqual(store.next_build_number("service-b", lambda: 0), 1)

    def test_in_memory_build_number_store_restores_missing_counter(self) -> None:
        from app.infrastructure.redis import InMemoryBuildNumberStore

        store = InMemoryBuildNumberStore()

        self.assertEqual(store.next_build_number("service-a", lambda: 41), 42)
        self.assertEqual(store.next_build_number("service-a", lambda: 99), 43)

    def test_in_memory_delivery_idempotency_rejects_duplicate_delivery(self) -> None:
        from app.infrastructure.redis import InMemoryBuildNumberStore

        store = InMemoryBuildNumberStore()

        self.assertTrue(store.claim_delivery("delivery-1", ttl_seconds=86400))
        self.assertFalse(store.claim_delivery("delivery-1", ttl_seconds=86400))




    def test_github_signature_validation_accepts_valid_sha256(self) -> None:
        import hashlib
        import hmac
        from app.modules.image_builds.github_webhooks import verify_github_signature

        body = b'{"zen":"ok"}'
        signature = "sha256=" + hmac.new(b"secret", body, hashlib.sha256).hexdigest()

        self.assertTrue(verify_github_signature(body, signature, "secret"))

    def test_repository_identity_normalization_matches_github_forms(self) -> None:
        from app.modules.image_builds.github_webhooks import repository_matches

        self.assertTrue(repository_matches("git@github.com:org/api.git", ["org/api"]))
        self.assertTrue(repository_matches("https://github.com/org/api.git", ["org/api"]))
        self.assertTrue(repository_matches("https://github.com/org/api", ["git@github.com:org/api.git"]))
        self.assertFalse(repository_matches("https://github.com/other/api.git", ["org/api"]))

    def test_parse_push_payload_extracts_build_relevant_fields(self) -> None:
        from app.modules.image_builds.github_webhooks import parse_github_push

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



    def create_service(self):
        project = self.project_service.create_project("Billing", "core billing")
        service = self.service_service.create_service(
            project_id=project.id,
            name="api",
            default_agent_id="agent-1",
            container_name="billing-api",
            image_repository_id=self.image_repository.id,
            ports=[{"host_port": 8080, "container_port": 80}],
            env=[{"key": "APP_ENV", "value": "prod", "sensitive": False, "note": None}],
            volumes=["/data/billing:/app/data"],
            network="backend",
            restart_policy="always",
            environment_configs=[
                {"environment_name": "production", "enabled": True, "agent_id": "agent-1"},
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
            ports=[{"host_port": 8080, "container_port": 8088}],
            network_ids=[network.id],
            restart_policy="always",
            environment_configs=[
                {"environment_name": "production", "enabled": True, "agent_id": "agent-1"},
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
                {"environment_name": "production", "enabled": True, "agent_id": "agent-1"},
            ],
        )
        return project, service

    def make_container_runtime_service(self):
        from app.modules.container_runtime.service import ContainerRuntimeService

        return ContainerRuntimeService(
            self.service_repo,
            self.project_repo,
            self.service_environment_repo,
            self.environment_repo,
            self.executor,
            agent_online=lambda agent_id: agent_id == "agent-1",
        )

    def test_project_creation_creates_default_production_environment_and_slug(self) -> None:
        project = self.project_service.create_project("Billing API", "core billing")

        environments = self.environment_service.list_environments(project.id)

        self.assertEqual(project.slug, "billing-api")
        self.assertEqual([item.name for item in environments], ["production"])
        self.assertTrue(environments[0].is_default)

    def test_production_project_environment_cannot_be_deleted(self) -> None:
        project = self.project_service.create_project("Billing")

        with self.assertRaisesRegex(ValueError, "production environment cannot be deleted"):
            self.environment_service.delete_environment(project.id, "production")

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
            ports=[{"host_port": 8080, "container_port": 80}],
            env=[{
                "key": "APP_ENV",
                "value": "production",
                "sensitive": False,
                "note": "应用运行环境",
            }],
            restart_policy="always",
            environment_configs=[
                {"environment_name": "production", "enabled": True, "agent_id": "agent-1"},
            ],
        )

        self.assertEqual(service.default_environment_name, "production")
        self.assertEqual(len(service.environments), 1)
        environment = service.environments[0]
        self.assertEqual(environment.environment_name, "production")
        self.assertEqual(environment.agent_id, "agent-1")
        self.assertEqual(environment.container_base_name, "api")
        self.assertEqual(environment.container_name, "billing_production_api")
        self.assertEqual(
            {key: environment.ports[0][key] for key in ("host_port", "container_port")},
            {"host_port": 8080, "container_port": 80},
        )
        self.assertTrue(environment.ports[0]["id"])
        self.assertTrue(environment.ports[0]["created_at"])
        self.assertTrue(environment.ports[0]["updated_at"])
        self.assertEqual({key: environment.env[0][key] for key in ("key", "value", "sensitive", "note")}, {
            "key": "APP_ENV",
            "value": "production",
            "sensitive": False,
            "note": "应用运行环境",
        })
        self.assertTrue(environment.env[0]["id"])
        self.assertTrue(environment.env[0]["created_at"])
        self.assertTrue(environment.env[0]["updated_at"])

    def test_service_environment_remark_is_persisted_on_update(self) -> None:
        project, service = self.create_service()

        updated = self.service_service.update_environment(
            project.id,
            service.id,
            "production",
            agent_id="agent-1",
            container_base_name="billing-api",
            ports=service.environments[0].ports,
            env=[{"key": "APP_ENV", "value": "prod", "sensitive": False, "note": None}],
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

    def test_environment_variable_tracks_its_own_update_time(self) -> None:
        project, service = self.create_service()
        environment = service.environments[0]
        original = dict(environment.env[0])

        unchanged = self.service_service.update_environment(
            project.id,
            service.id,
            "production",
            env=[original],
        ).env[0]
        self.assertEqual(unchanged["id"], original["id"])
        self.assertEqual(unchanged["created_at"], original["created_at"])
        self.assertEqual(unchanged["updated_at"], original["updated_at"])

        changed_input = {**unchanged, "value": "updated"}
        changed = self.service_service.update_environment(
            project.id,
            service.id,
            "production",
            env=[changed_input],
        ).env[0]
        self.assertEqual(changed["id"], original["id"])
        self.assertEqual(changed["created_at"], original["created_at"])
        self.assertNotEqual(changed["updated_at"], original["updated_at"])

    def test_port_mapping_tracks_its_own_update_time(self) -> None:
        project, service = self.create_service()
        original = dict(service.environments[0].ports[0])

        unchanged = self.service_service.update_environment(
            project.id,
            service.id,
            "production",
            ports=[original],
        ).ports[0]
        self.assertEqual(unchanged["id"], original["id"])
        self.assertEqual(unchanged["created_at"], original["created_at"])
        self.assertEqual(unchanged["updated_at"], original["updated_at"])

        changed = self.service_service.update_environment(
            project.id,
            service.id,
            "production",
            ports=[{**unchanged, "host_port": 8081}],
        ).ports[0]
        self.assertEqual(changed["id"], original["id"])
        self.assertEqual(changed["created_at"], original["created_at"])
        self.assertNotEqual(changed["updated_at"], original["updated_at"])

    def test_enable_non_default_environment_copies_default_config(self) -> None:
        project, service = self.create_service()
        self.environment_service.create_environment(project.id, "prod")

        prod = self.service_service.enable_environment(
            project.id,
            service.id,
            "prod",
            agent_id="agent-1",
        )

        self.assertEqual(prod.environment_name, "prod")
        self.assertEqual(prod.agent_id, "agent-1")
        self.assertEqual(prod.container_base_name, "billing-api")
        self.assertEqual(prod.container_name, "billing_prod_billing_api")
        self.assertEqual(
            {key: prod.ports[0][key] for key in ("host_port", "container_port")},
            {"host_port": 8080, "container_port": 80},
        )

    def test_enable_environment_uses_selected_agent_and_imports_variables_from_another_environment(self) -> None:
        project = self.project_service.create_project("Billing")
        self.environment_service.create_environment(project.id, "staging")
        target = self.service_service.create_service(
            project_id=project.id,
            name="target",
            container_name="target",
            image_repository_id=self.image_repository.id,
            env=[{
                "key": "SHARED_TOKEN",
                "value": "production-value",
                "sensitive": True,
                "note": "共享令牌",
            }],
            environment_configs=[
                {"environment_name": "production", "enabled": True, "agent_id": "agent-1"},
            ],
        )

        staging = self.service_service.enable_environment(
            project.id,
            target.id,
            "staging",
            agent_id="agent-2",
            import_variables_from_environment_name="production",
        )

        self.assertEqual(staging.agent_id, "agent-2")
        self.assertEqual({key: staging.env[0][key] for key in ("key", "value", "sensitive", "note")}, {
            "key": "SHARED_TOKEN",
            "value": "production-value",
            "sensitive": True,
            "note": "共享令牌",
        })
        self.assertTrue(staging.env[0]["id"])
        self.assertTrue(staging.env[0]["created_at"])
        self.assertTrue(staging.env[0]["updated_at"])

    def test_production_service_environment_cannot_be_deleted(self) -> None:
        project, service = self.create_service()

        with self.assertRaisesRegex(ValueError, "production service environment cannot be deleted"):
            self.service_service.delete_environment(project.id, service.id, "production")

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
                {"environment_name": "production", "enabled": True, "agent_id": "agent-1"},
                {"environment_name": "prod", "enabled": True, "agent_id": "agent-2"},
                {"environment_name": "stage", "enabled": False, "agent_id": ""},
            ],
        )

        environments = {
            environment.environment_name: environment
            for environment in service.environments
        }
        self.assertEqual(sorted(environments), ["prod", "production"])
        self.assertEqual(environments["production"].agent_id, "agent-1")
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
                    {"environment_name": "production", "enabled": False, "agent_id": ""},
                ],
            )

    def test_logical_network_creates_environment_networks(self) -> None:
        project = self.project_service.create_project("Billing")
        self.environment_service.create_environment(project.id, "prod")

        networks = self.network_service.create_network(project.id, "backend")

        self.assertEqual(
            [(item.environment_name, item.name, item.docker_name) for item in networks],
            [
                ("production", "backend", "billing_production_backend"),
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

    def test_service_logical_network_applies_to_every_environment(self) -> None:
        project = self.project_service.create_project("Billing")
        self.environment_service.create_environment(project.id, "dev")
        networks = self.network_service.create_network(project.id, "backend")
        logical_network = next(item for item in networks if item.environment_name == "production")

        service = self.service_service.create_service(
            project_id=project.id,
            name="api",
            default_agent_id="agent-1",
            container_name="api",
            image_repository_id=self.image_repository.id,
            network_ids=[logical_network.id],
            environment_configs=[
                {"environment_name": "production", "enabled": True, "agent_id": "agent-1"},
                {"environment_name": "dev", "enabled": True, "agent_id": "agent-1"},
            ],
        )

        self.assertEqual(
            {
                environment.environment_name: [network.docker_name for network in environment.networks]
                for environment in service.environments
            },
            {
                "dev": ["billing_dev_backend"],
                "production": ["billing_production_backend"],
            },
        )

        updated = self.service_service.update_service(project.id, service.id, network_ids=[])
        self.assertTrue(all(not environment.networks for environment in updated.environments))

    def test_new_service_environment_inherits_service_logical_networks(self) -> None:
        project = self.project_service.create_project("Billing")
        networks = self.network_service.create_network(project.id, "backend")
        logical_network = next(item for item in networks if item.environment_name == "production")
        service = self.service_service.create_service(
            project_id=project.id,
            name="api",
            default_agent_id="agent-1",
            container_name="api",
            image_repository_id=self.image_repository.id,
            network_ids=[logical_network.id],
            environment_configs=[
                {"environment_name": "production", "enabled": True, "agent_id": "agent-1"},
            ],
        )
        self.environment_service.create_environment(project.id, "dev")

        environment = self.service_service.enable_environment(
            project.id,
            service.id,
            "dev",
            agent_id="agent-1",
        )

        self.assertEqual(
            [network.docker_name for network in environment.networks],
            ["billing_dev_backend"],
        )

    def test_deployment_requires_enabled_environment(self) -> None:
        project, service = self.create_service()
        self.environment_service.create_environment(project.id, "prod")

        with self.assertRaisesRegex(ValueError, "service environment is not enabled"):
            self.deployment_service.start_deployment(project.id, service.id, "prod", "v1")

    def test_deployment_uses_service_environment_snapshot(self) -> None:
        project, service = self.create_service()

        deployment = self.deployment_service.start_deployment(project.id, service.id, "production", "v1")

        self.assertEqual(deployment.environment_name, "production")
        self.assertEqual(deployment.target_agent_id, "agent-1")
        self.assertEqual(deployment.container_name, "billing_production_billing_api")
        self.assertEqual(deployment.image_tag, "v1")

    def test_runtime_service_defaults_to_project_default_environment(self) -> None:
        project, service = self.create_service()
        runtime = self.make_container_runtime_service()

        environment = runtime._require_service_environment(project.id, service.id, None)

        self.assertEqual(environment.environment_name, "production")
        self.assertEqual(environment.container_name, "billing_production_billing_api")

    def test_runtime_service_rejects_disabled_environment(self) -> None:
        project, service = self.create_service()
        self.environment_service.create_environment(project.id, "prod")
        runtime = self.make_container_runtime_service()

        with self.assertRaisesRegex(ValueError, "service environment is not enabled"):
            runtime._require_service_environment(project.id, service.id, "prod")

    def test_create_deployment_request_requires_environment_name(self) -> None:
        from pydantic import ValidationError

        from app.modules.deployments.schemas import CreateDeploymentRequest

        with self.assertRaises(ValidationError):
            CreateDeploymentRequest.model_validate({"image_tag": "v1"})

        request = CreateDeploymentRequest.model_validate(
            {"environment_name": "production", "image_tag": "v1"}
        )
        self.assertEqual(request.environment_name, "production")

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




    def test_service_requires_known_default_agent(self) -> None:
        project = self.project_service.create_project("Billing")

        with self.assertRaisesRegex(ValueError, "unknown default agent"):
            self.service_service.create_service(
                project_id=project.id,
                name="api",
                container_name="billing-api",
                image_repository_id=self.image_repository.id,
                environment_configs=[
                {"environment_name": "production", "enabled": True, "agent_id": "missing-agent"},
                ],
            )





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



    def test_image_build_branches_response_accepts_domain_branch_objects(self) -> None:
        from app.modules.image_builds.domain import ImageBuildBranch
        from app.modules.image_builds.schemas import ImageBuildBranchesResponse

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









    def test_parse_single_container_compose_file_into_service_payload(self) -> None:
        from app.modules.services.service import parse_compose_service_config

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
        self.assertEqual(payload["ports"], [{"host_port": 8010, "container_port": 80}])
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
            [
                {
                    "key": "UNIPORTAL_STORAGE_PATH",
                    "value": "/data/uniportal",
                    "sensitive": False,
                    "note": None,
                },
                {
                    "key": "UNIPORTAL_SYNC_INTERVAL_SECONDS",
                    "value": "10",
                    "sensitive": False,
                    "note": None,
                },
                {
                    "key": "DATA_DIR",
                    "value": "/app/data",
                    "sensitive": False,
                    "note": None,
                },
            ],
        )
        self.assertEqual(payload["restart_policy"], "unless-stopped")

    def test_parse_compose_file_rejects_multiple_services(self) -> None:
        from app.modules.services.service import parse_compose_service_config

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
        from app.modules.services.service import parse_compose_service_config

        with self.assertRaisesRegex(ValueError, "image repository is not registered"):
            parse_compose_service_config(
                """
services:
  api:
    image: registry.example.com/billing/missing:latest
""",
                self.image_registry_service,
            )


    async def test_running_deployment_locks_same_agent_and_container(self) -> None:
        project, service = self.create_service()
        self.deployment_repo.create_deployment(
            project_id=project.id,
            service_id=service.id,
            environment_name="production",
            target_agent_id="agent-1",
            container_name="billing_production_billing_api",
            image_tag="old",
            resolved_image="registry.example.com/billing/api:old",
            status="Running",
        )

        with self.assertRaisesRegex(ValueError, "deployment already running"):
            self.deployment_service.start_deployment(project.id, service.id, "production", "new")










    async def test_container_status_collects_inspect_and_stats_without_logs(self):
        from app.modules.container_runtime.service import ContainerRuntimeService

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
        self.assertEqual(self.executor.commands[0], "docker inspect --format '{{json .}}' billing_production_billing_api")
        self.assertEqual(self.executor.commands[1], "docker stats --no-stream --format '{{json .}}' billing_production_billing_api")

    async def test_container_resource_parser_reads_disk_and_network_io(self):
        from app.modules.container_runtime.service import ContainerRuntimeService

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

        resources = await runtime._read_resources("agent-1", "billing_production_billing_api")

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
        from app.modules.container_runtime.service import (
            ContainerRuntimeService,
            InMemoryContainerResourceHistoryStore,
        )

        project, service = self.create_service()
        now = datetime(2026, 6, 23, 12, 0, tzinfo=timezone.utc)
        self.executor.results = [
            FakeCommandResult(
                0,
                '{"Name":"billing_production_billing_api","CPUPerc":"22.25%",'
                '"MemUsage":"256MiB / 2GiB","MemPerc":"12.50%",'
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
        self.assertEqual(history.container_name, "billing_production_billing_api")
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
        self.assertEqual(
            self.executor.commands,
            [
                "docker stats --no-stream --format '{{json .}}' "
                "billing_production_billing_api"
            ],
        )

    async def test_resource_sampler_groups_containers_by_agent(self):
        from app.modules.container_runtime.service import (
            ContainerRuntimeService,
            InMemoryContainerResourceHistoryStore,
        )

        project, api_service = self.create_service()
        worker_service = self.service_service.create_service(
            project_id=project.id,
            name="worker",
            default_agent_id="agent-1",
            container_name="billing-worker",
            image_repository_id=self.image_repository.id,
            environment_configs=[
                {"environment_name": "production", "enabled": True, "agent_id": "agent-1"},
            ],
        )
        api_environment = self.service_environment_repo.get_environment(
            api_service.id,
            "production",
        )
        worker_environment = self.service_environment_repo.get_environment(
            worker_service.id,
            "production",
        )
        assert api_environment is not None
        assert worker_environment is not None
        self.executor.results = [
            FakeCommandResult(
                0,
                '{"Name":"billing_production_billing_api","CPUPerc":"10%",'
                '"MemUsage":"128MiB / 1GiB","MemPerc":"12.5%",'
                '"BlockIO":"1kB / 2kB","NetIO":"3kB / 4kB"}\n'
                '{"Name":"billing_production_billing_worker","CPUPerc":"20%",'
                '"MemUsage":"256MiB / 1GiB","MemPerc":"25%",'
                '"BlockIO":"5kB / 6kB","NetIO":"7kB / 8kB"}\n',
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
        )

        await runtime.sample_all_running_containers()

        api_history = await history_store.list("agent-1", api_environment.container_name)
        worker_history = await history_store.list("agent-1", worker_environment.container_name)
        self.assertEqual(len(api_history.items), 1)
        self.assertEqual(api_history.items[0].cpu_percent, 10.0)
        self.assertEqual(len(worker_history.items), 1)
        self.assertEqual(worker_history.items[0].cpu_percent, 20.0)
        self.assertEqual(
            self.executor.commands,
            [
                "docker stats --no-stream --format '{{json .}}' "
                "billing_production_billing_api billing_production_billing_worker"
            ],
        )


    async def test_resource_sampler_lifecycle_starts_once_and_stops(self):
        from app.modules.container_runtime.service import ContainerRuntimeService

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
        from app.bootstrap.presenters import _container_resource_history_view
        from app.modules.container_runtime.service import (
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
        from app.modules.container_runtime.service import ContainerRuntimeService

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
        self.assertEqual(logs.container_name, "billing_production_billing_api")
        self.assertEqual(logs.logs, "ready\nwarning\n")
        self.assertEqual(self.executor.commands, ["docker logs --tail 200 --timestamps billing_production_billing_api"])

    async def test_container_status_returns_not_found_without_stats(self):
        from app.modules.container_runtime.service import ContainerRuntimeService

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
        from app.modules.container_runtime.service import ContainerRuntimeService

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
                "docker start billing_production_billing_api",
                "docker stop billing_production_billing_api",
                "docker restart billing_production_billing_api",
            ],
        )

    async def test_container_delete_force_removes_container_against_default_agent(self):
        from app.modules.container_runtime.service import ContainerRuntimeService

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
        self.assertEqual(deleted.container_name, "billing_production_billing_api")
        self.assertTrue(deleted.ok)
        self.assertEqual(deleted.message, "billing-api")
        self.assertEqual(self.executor.commands, ["docker rm -f billing_production_billing_api"])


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
    from app.modules.agents.schemas import RuntimeOperationResultPayload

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
