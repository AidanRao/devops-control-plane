from __future__ import annotations

import unittest
import base64
from types import SimpleNamespace

import pytest
from nacl.secret import SecretBox
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.infrastructure.database.base import metadata
from app.infrastructure.database import model_registry as _model_registry
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.deliveries.domain import ImageDeliverySource
from app.modules.deliveries.service import DeliveryService
from app.modules.deployments.domain import Deployment
from app.modules.image_builds.domain import ImageBuild
from app.modules.services.domain import BranchTracking, DockerService, ServiceEnvironment
from app.modules.services.schemas import BranchTrackingPayload
from app.shared.deployment_snapshots import DeploymentSnapshotCodec


@pytest.mark.parametrize(
    ("operator", "values", "branch", "matches"),
    [
        ("is", ["main"], "main", True),
        ("is", ["Main"], "main", False),
        ("is_not", ["main"], "feature", True),
        ("in", ["main", "release"], "release", True),
        ("not_in", ["main", "release"], "feature", True),
        ("not_in", ["main", "release"], "main", False),
    ],
)
def test_branch_tracking_exact_match(operator, values, branch, matches):
    tracking = BranchTracking(enabled=True, operator=operator, branches=values)
    assert tracking.matches(branch) is matches


def test_branch_tracking_payload_normalizes_and_validates():
    payload = BranchTrackingPayload(enabled=True, operator="in", branches=[" main ", "main", "release"])
    assert payload.branches == ["main", "release"]
    with pytest.raises(ValueError, match="exactly one"):
        BranchTrackingPayload(enabled=True, operator="is", branches=["main", "release"])
    with pytest.raises(ValueError, match="at least one"):
        BranchTrackingPayload(enabled=True, operator="not_in", branches=[])
    with pytest.raises(ValueError, match="refs/heads"):
        BranchTrackingPayload(enabled=True, operator="is", branches=["refs/heads/main"])


class DeliveryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
        metadata.create_all(self.engine)
        self.factory = sessionmaker(bind=self.engine, future=True)
        self.repository = DeliveryRepository(self.factory)
        self.environments = {
            name: SimpleNamespace(
                environment_name=name,
                enabled=True,
                branch_tracking=BranchTracking(enabled=True, operator="is", branches=["main"]),
            )
            for name in ["production", "staging"]
        }

    def tearDown(self):
        self.engine.dispose()

    def enqueue(self, service):
        return service.enqueue_github_delivery(
            project_id="project-1",
            service_id="service-1",
            github_delivery_id="delivery-1",
            git_branch="main",
            commit_sha="abc123456",
            trigger_payload={"sender": "octocat"},
            environment_names=["production", "staging"],
        )

    def make_service(self, *, build_status="Succeeded", failed_environment=""):
        builds = {}
        deployments = {}
        build_overrides = []
        deployment_options = []

        class BuildRepository:
            def find_active(self, *_args): return None
            def save_build(self, build): builds[build.id] = build; return build

        class ImageService:
            repository = BuildRepository()
            service_repository = SimpleNamespace(get_service=lambda _id: SimpleNamespace(id="service-1", build_agent_id="builder"))
            def get_build(self, build_id): return builds.get(build_id)
            def start_auto_build_from_commit(
                self,
                project_id,
                service_id,
                git_ref,
                commit_sha,
                trigger_payload,
                delivery_run_id=None,
                service_override=None,
            ):
                build_overrides.append(service_override)
                build = ImageBuild(
                    id="build-1", project_id=project_id, service_id=service_id,
                    agent_id="builder", git_repository="repo", git_branch=git_ref.removeprefix("refs/heads/"),
                    build_context_dir=".", image_tag="1-abc1234", resolved_image="registry/api:1-abc1234",
                    commit_sha=commit_sha, delivery_run_id=delivery_run_id,
                )
                builds[build.id] = build
                return build
            async def run_build_job(self, build_id):
                build = builds[build_id]
                build.status = build_status
                if build_status == "Succeeded":
                    build.image_digest = "sha256:" + ("b" * 64)
                return build

        class DeploymentRepository:
            def save_deployment(self, deployment): deployments[deployment.id] = deployment; return deployment

        class DeployService:
            repository = DeploymentRepository()
            def get_deployment(self, deployment_id): return deployments.get(deployment_id)
            def start_deployment(
                self,
                project_id,
                service_id,
                environment_name,
                image_tag,
                delivery_run_id=None,
                **options,
            ):
                deployment_options.append(options)
                deployment = Deployment(
                    id=f"deploy-{environment_name}", project_id=project_id, service_id=service_id,
                    environment_name=environment_name, target_agent_id=environment_name,
                    container_name=environment_name, image_tag=image_tag,
                    resolved_image=f"registry/api:{image_tag}", delivery_run_id=delivery_run_id,
                )
                deployments[deployment.id] = deployment
                return deployment
            async def run_deployment_job(self, deployment_id):
                deployment = deployments[deployment_id]
                deployment.status = "Failed" if deployment.environment_name == failed_environment else "Succeeded"
                return deployment

        environment_repository = SimpleNamespace(
            get_environment=lambda _service_id, name: self.environments.get(name)
        )
        delivery_service = DeliveryService(
            self.repository, ImageService(), DeployService(), environment_repository
        )
        delivery_service.test_build_overrides = build_overrides
        delivery_service.test_deployment_options = deployment_options
        return delivery_service, builds, deployments

    async def test_successful_build_fans_out_to_all_environments(self):
        service, builds, deployments = self.make_service()
        run = self.enqueue(service)

        completed = await service.run(run.id)

        self.assertEqual(completed.status, "Succeeded")
        self.assertEqual(len(builds), 1)
        self.assertEqual(set(deployments), {"deploy-production", "deploy-staging"})
        self.assertTrue(all(target.status == "Succeeded" for target in completed.targets))
        self.assertTrue(
            all(
                options["image_digest"] == "sha256:" + ("b" * 64)
                for options in service.test_deployment_options
            )
        )

    async def test_target_failure_does_not_stop_other_environment(self):
        service, _builds, deployments = self.make_service(failed_environment="staging")
        run = self.enqueue(service)

        completed = await service.run(run.id)

        self.assertEqual(completed.status, "PartiallyFailed")
        self.assertEqual(deployments["deploy-production"].status, "Succeeded")
        self.assertEqual(deployments["deploy-staging"].status, "Failed")

    async def test_build_failure_creates_no_deployments(self):
        service, _builds, deployments = self.make_service(build_status="Failed")
        run = self.enqueue(service)

        completed = await service.run(run.id)

        self.assertEqual(completed.status, "Failed")
        self.assertEqual(deployments, {})

    async def test_image_delivery_skips_build_and_deploys_exact_digest(self):
        service, builds, deployments = self.make_service()
        run, _ = self.repository.create(
            project_id="project-1",
            service_id="service-1",
            trigger_id="manual-image:1",
            source=ImageDeliverySource(
                repository_id="repository-1",
                repository="registry.example/api",
                tag="release-42",
                digest="sha256:" + ("a" * 64),
            ),
            trigger_payload={"manual": {"source_type": "image"}},
            environment_names=["production"],
        )

        completed = await service.run(run.id)

        self.assertEqual(completed.status, "Succeeded")
        self.assertEqual(builds, {})
        self.assertEqual(set(deployments), {"deploy-production"})
        self.assertEqual(
            service.test_deployment_options[0]["image_digest"],
            "sha256:" + ("a" * 64),
        )
        self.assertEqual(
            service.test_deployment_options[0]["resolved_image"],
            "registry.example/api:release-42",
        )

    async def test_latest_queued_commit_supersedes_previous_run(self):
        service, _builds, _deployments = self.make_service()
        first = self.enqueue(service)
        second = service.enqueue_github_delivery(
            project_id="project-1", service_id="service-1", github_delivery_id="delivery-2",
            git_branch="main", commit_sha="def987654", trigger_payload={},
            environment_names=["production"],
        )

        self.assertEqual(self.repository.get(first.id).status, "Superseded")
        self.assertEqual(second.status, "Queued")

    async def test_duplicate_github_delivery_is_idempotent(self):
        service, _builds, _deployments = self.make_service()
        first = self.enqueue(service)
        duplicate = self.enqueue(service)
        self.assertEqual(duplicate.id, first.id)

    async def test_snapshot_configuration_drives_queued_build_and_deployment(self):
        from app.core.config import settings

        encoded_key = base64.b64encode(b"k" * SecretBox.KEY_SIZE).decode("ascii")
        previous_key = settings.DEPLOYMENT_SNAPSHOT_ENCRYPTION_KEY
        settings.DEPLOYMENT_SNAPSHOT_ENCRYPTION_KEY = encoded_key
        try:
            codec = DeploymentSnapshotCodec(encoded_key)
            snapshotted_service = DockerService(
                id="service-1",
                project_id="project-1",
                name="api",
                image_repository_id="repository-1",
                image_repository="registry.example/acme/api",
                build_enabled=True,
                build_agent_id="snapshot-builder",
                github_installation_id=10,
                github_repository_id=20,
                github_repository_full_name="acme/api",
            )
            snapshotted_environment = ServiceEnvironment(
                id="environment-1",
                project_id="project-1",
                service_id="service-1",
                environment_name="production",
                agent_id="snapshot-agent",
                container_base_name="api",
                container_name="project_production_api",
                env=[
                    {
                        "key": "TOKEN",
                        "value": "snapshot-secret",
                        "sensitive": True,
                    }
                ],
                branch_tracking=BranchTracking(
                    enabled=True,
                    operator="is",
                    branches=["main"],
                ),
            )
            service_snapshot = codec.service_snapshot(
                snapshotted_service,
                image_repository=snapshotted_service.image_repository,
            )
            environment_snapshot = codec.environment_snapshot(
                snapshotted_environment
            )
            service, _builds, _deployments = self.make_service()
            run = service.enqueue_github_delivery(
                project_id="project-1",
                service_id="service-1",
                github_delivery_id="snapshot-delivery",
                git_branch="main",
                commit_sha="abc123456",
                trigger_payload={},
                environment_names=["production"],
                service_config_snapshot=service_snapshot,
                environment_snapshots={"production": environment_snapshot},
            )

            completed = await service.run(run.id)

            self.assertEqual(completed.status, "Succeeded")
            self.assertEqual(
                service.test_build_overrides[0].build_agent_id,
                "snapshot-builder",
            )
            self.assertEqual(
                service.test_deployment_options[0]["service_config_snapshot"],
                service_snapshot,
            )
            self.assertEqual(
                service.test_deployment_options[0]["environment_config_snapshot"],
                environment_snapshot,
            )
        finally:
            settings.DEPLOYMENT_SNAPSHOT_ENCRYPTION_KEY = previous_key
