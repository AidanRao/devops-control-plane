from __future__ import annotations

import uuid
import re
from typing import TYPE_CHECKING, Callable, Dict, List, Mapping, Optional

import yaml

from ..image_builds.domain import SUPPORTED_BUILD_PLATFORMS
from ..projects.domain import Project
from ..projects.repository import ProjectRepository
from ..services.domain import DockerService
from ..services.repository import ServiceEnvironmentRepository, ServiceRepository
from .domain import Deployment
from .repository import DeploymentRepository
from ...shared.deployment_snapshots import DeploymentSnapshotCodec
from ...core.config import settings
from ...shared.utils import utcnow

if TYPE_CHECKING:
    from ..image_registries.service import ImageRegistryService
from ..services.service import slugify_name


class DeploymentService:
    def __init__(
        self,
        repository: DeploymentRepository,
        service_repository: ServiceRepository,
        service_environment_repository: ServiceEnvironmentRepository,
        project_repository: ProjectRepository,
        runner,
        agent_online: Callable[[str], bool],
        image_registry_service: ImageRegistryService,
    ) -> None:
        self.repository = repository
        self.service_repository = service_repository
        self.service_environment_repository = service_environment_repository
        self.project_repository = project_repository
        self.runner = runner
        self.agent_online = agent_online
        self.image_registry_service = image_registry_service

    def list_deployments(
        self,
        project_id: str,
        service_id: str,
        environment_name: Optional[str] = None,
    ) -> List[Deployment]:
        return self.repository.list_deployments(project_id, service_id, environment_name)

    def get_deployment(self, deployment_id: str) -> Optional[Deployment]:
        return self.repository.get_deployment(deployment_id)

    def start_deployment(
        self,
        project_id: str,
        service_id: str,
        environment_name: str,
        image_tag: Optional[str] = None,
        delivery_run_id: Optional[str] = None,
        service_config_snapshot: Optional[dict] = None,
        environment_config_snapshot: Optional[dict] = None,
        image_digest: Optional[str] = None,
        image_repository_id: Optional[str] = None,
        resolved_image: Optional[str] = None,
    ) -> Deployment:
        if image_tag is None:
            raise ValueError("environment and image tag are required")
        if self.project_repository.get_project(project_id) is None:
            raise KeyError("project not found")
        persisted_service = self.service_repository.get_service(service_id)
        if persisted_service is None or persisted_service.project_id != project_id:
            raise KeyError("service not found")

        if service_config_snapshot and environment_config_snapshot:
            codec = self._snapshot_codec()
            service = codec.restore_service(service_config_snapshot)
            service_environment = codec.restore_environment(
                environment_config_snapshot
            )
            if (
                service.id != service_id
                or service.project_id != project_id
                or service_environment.service_id != service_id
            ):
                raise ValueError("delivery configuration snapshot does not match")
        else:
            service = persisted_service
            service_environment = None

        clean_environment_name = slugify_name(environment_name)
        clean_tag = image_tag.strip()
        if not clean_tag:
            raise ValueError("image tag is required")
        if "/" in clean_tag or ":" in clean_tag:
            raise ValueError("image tag must not include a repository or ':'")

        service_environment = service_environment or (
            self.service_environment_repository.get_environment(
                service_id,
                clean_environment_name,
            )
        )
        if service_environment is None:
            raise ValueError("service environment does not exist")
        if service_environment.environment_name != clean_environment_name:
            raise ValueError("delivery environment snapshot does not match")

        if self.repository.find_active(service_environment.agent_id, service_environment.container_name):
            raise ValueError("deployment already running for this agent and container")
        if not self.agent_online(service_environment.agent_id):
            raise ValueError("agent is offline")

        resolved_repository_id = (
            str(image_repository_id or "").strip()
            or service.image_repository_id
        )
        image_repository = (
            self.image_registry_service.resolve_repository_full_name(
                resolved_repository_id
            )
        )
        resolved_reference = str(resolved_image or "").strip() or (
            f"{image_repository}:{clean_tag}"
        )
        resolved_digest = str(image_digest or "").strip() or (
            self.image_registry_service.resolve_tag_digest(
                resolved_repository_id,
                clean_tag,
            )
        )
        if not resolved_digest.startswith("sha256:"):
            raise ValueError("image digest is required")
        expected_reference = f"{image_repository}:{clean_tag}"
        if resolved_reference != expected_reference:
            raise ValueError("deployment image repository or tag does not match")
        deployment = self.repository.create_deployment(
            project_id=project_id,
            service_id=service_id,
            environment_name=service_environment.environment_name,
            target_agent_id=service_environment.agent_id,
            container_name=service_environment.container_name,
            image_tag=clean_tag,
            resolved_image=resolved_reference,
            image_digest=resolved_digest,
            image_repository_id=resolved_repository_id,
            delivery_run_id=delivery_run_id,
            service_config_snapshot=service_config_snapshot,
            environment_config_snapshot=environment_config_snapshot,
            status="Pending",
        )
        self.repository.save_deployment(deployment)
        return deployment

    async def run_deployment_job(self, deployment_id: str) -> Deployment:
        deployment = self.repository.get_deployment(deployment_id)
        if deployment is None:
            raise KeyError("deployment not found")
        if deployment.status != "Running":
            return deployment

        if deployment.started_at is None:
            deployment.started_at = utcnow()
            deployment.updated_at = deployment.started_at
            self.repository.save_deployment(deployment)

        if (
            deployment.service_config_snapshot
            and deployment.environment_config_snapshot
        ):
            codec = self._snapshot_codec()
            service = codec.restore_service(deployment.service_config_snapshot)
            service_environment = codec.restore_environment(
                deployment.environment_config_snapshot
            )
        else:
            service = self.service_repository.get_service(deployment.service_id)
            service_environment = self.service_environment_repository.get_environment(
                deployment.service_id,
                deployment.environment_name,
            )
        if service is None or service_environment is None:
            deployment.status = "Failed"
            deployment.finished_at = utcnow()
            deployment.updated_at = deployment.finished_at
            self.repository.save_deployment(deployment)
            return deployment
        registry_auth = self.image_registry_service.resolve_repository_runtime_auth(
            deployment.image_repository_id
        )
        try:
            await self.runner.run(
                deployment,
                service,
                service_environment,
                registry_auth,
                self.repository.save_deployment,
            )
        except Exception:
            deployment.status = "Failed"
            raise
        finally:
            deployment.finished_at = utcnow()
            deployment.updated_at = deployment.finished_at
            self.repository.save_deployment(deployment)
        return deployment

    @staticmethod
    def _snapshot_codec() -> DeploymentSnapshotCodec:
        return DeploymentSnapshotCodec(settings.DEPLOYMENT_SNAPSHOT_ENCRYPTION_KEY)
