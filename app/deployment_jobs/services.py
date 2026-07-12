from __future__ import annotations

import uuid
import re
from typing import TYPE_CHECKING, Callable, Dict, List, Mapping, Optional

import yaml

from ..deployments.domain import (
    SUPPORTED_BUILD_PLATFORMS,
    Deployment,
    DockerService,
    ImageBuild,
    ImageBuildBranch,
    ImageBuildPage,
    Project,
    ProjectEnvironment,
    ProjectNetwork,
    ServiceEnvironment,
    utcnow,
)
from ..deployments.repositories import (
    DeploymentRepository,
    ImageBuildRepository,
    ProjectNetworkRepository,
    ProjectRepository,
    ProjectEnvironmentRepository,
    ServiceEnvironmentRepository,
    ServiceRepository,
)

if TYPE_CHECKING:
    from ..image_registries.services import ImageRegistryService


def slugify_name(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9-]+", "-", str(value or "").strip().lower())
    cleaned = re.sub(r"-+", "-", cleaned).strip("-")
    if not cleaned:
        raise ValueError("name must contain letters or numbers")
    return cleaned


def make_container_name(project_slug: str, environment_name: str, container_base_name: str) -> str:
    return "_".join(
        [
            slugify_name(project_slug).replace("-", "_"),
            slugify_name(environment_name).replace("-", "_"),
            slugify_name(container_base_name).replace("-", "_"),
        ]
    )


def make_network_docker_name(project_slug: str, environment_name: str, network_name: str) -> str:
    return "_".join(
        [
            slugify_name(project_slug).replace("-", "_"),
            slugify_name(environment_name).replace("-", "_"),
            slugify_name(network_name).replace("-", "_"),
        ]
    )


def parse_compose_service_config(
    content: str,
    image_registry_service: ImageRegistryService,
) -> Dict[str, object]:
    try:
        document = yaml.safe_load(content) or {}
    except yaml.YAMLError as exc:
        raise ValueError(f"invalid docker compose yaml: {exc}") from exc
    if not isinstance(document, Mapping):
        raise ValueError("docker compose content must be a mapping")

    services = document.get("services")
    if not isinstance(services, Mapping) or len(services) != 1:
        raise ValueError("docker compose must define exactly one service")

    service_name, service_config = next(iter(services.items()))
    if not isinstance(service_config, Mapping):
        raise ValueError("docker compose service config must be a mapping")

    container_name = str(service_config.get("container_name") or service_name).strip()
    image = str(service_config.get("image") or "").strip()
    if not image:
        raise ValueError("docker compose service image is required")

    return {
        "name": str(service_name).strip(),
        "default_agent_id": "",
        "container_name": container_name,
        "image_repository_id": image_registry_service.find_repository_for_image(image).id,
        "ports": _parse_compose_ports(service_config.get("ports")),
        "env": _parse_compose_environment(service_config.get("environment")),
        "volumes": _parse_compose_volumes(service_config.get("volumes")),
        "network_ids": [],
        "restart_policy": str(service_config.get("restart") or "unless-stopped").strip(),
        "memory_limit_mb": 1024,
        "cpu_limit": 2,
        "health_check_port": 0,
        "health_check_path": "/",
        "health_check_timeout_seconds": 5,
        "health_check_interval_seconds": 2,
        "health_check_retries": 5,
    }

def _parse_compose_ports(value: object) -> List[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError("docker compose ports must be a list")

    ports: List[str] = []
    for item in value:
        if isinstance(item, str):
            ports.append(item.strip())
        elif isinstance(item, Mapping):
            target = item.get("target")
            published = item.get("published")
            if target is None:
                raise ValueError("docker compose port target is required")
            protocol = str(item.get("protocol") or "").strip()
            prefix = f"{published}:" if published is not None else ""
            suffix = f"/{protocol}" if protocol and protocol != "tcp" else ""
            ports.append(f"{prefix}{target}{suffix}")
        else:
            raise ValueError("docker compose ports must contain strings or mappings")
    return [port for port in ports if port]


def _parse_compose_environment(value: object) -> Dict[str, str]:
    if value is None:
        return {}
    if isinstance(value, Mapping):
        return {str(key): "" if item is None else str(item) for key, item in value.items()}
    if not isinstance(value, list):
        raise ValueError("docker compose environment must be a list or mapping")

    env: Dict[str, str] = {}
    for item in value:
        text = str(item)
        key, separator, item_value = text.partition("=")
        if not key:
            raise ValueError("docker compose environment variable name is required")
        env[key] = item_value if separator else ""
    return env


def _parse_compose_volumes(value: object) -> List[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError("docker compose volumes must be a list")

    volumes: List[str] = []
    for item in value:
        if isinstance(item, str):
            volumes.append(item.strip())
        elif isinstance(item, Mapping):
            source = str(item.get("source") or "").strip()
            target = str(item.get("target") or "").strip()
            if not source or not target:
                raise ValueError("docker compose volume source and target are required")
            mode = "ro" if item.get("read_only") else str(item.get("mode") or "").strip()
            volumes.append(":".join(part for part in [source, target, mode] if part))
        else:
            raise ValueError("docker compose volumes must contain strings or mappings")
    return [volume for volume in volumes if volume]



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
    ) -> Deployment:
        if image_tag is None:
            raise ValueError("environment and image tag are required")
        if self.project_repository.get_project(project_id) is None:
            raise KeyError("project not found")
        service = self.service_repository.get_service(service_id)
        if service is None or service.project_id != project_id:
            raise KeyError("service not found")

        clean_environment_name = slugify_name(environment_name)
        clean_tag = image_tag.strip()
        if not clean_tag:
            raise ValueError("image tag is required")
        if "/" in clean_tag or ":" in clean_tag:
            raise ValueError("image tag must not include a repository or ':'")

        service_environment = self.service_environment_repository.get_environment(
            service_id,
            clean_environment_name,
        )
        if service_environment is None or not service_environment.enabled:
            raise ValueError("service environment is not enabled")

        if self.repository.find_active(service_environment.agent_id, service_environment.container_name):
            raise ValueError("deployment already running for this agent and container")
        if not self.agent_online(service_environment.agent_id):
            raise ValueError("agent is offline")

        image_repository = self.image_registry_service.resolve_repository_full_name(
            service.image_repository_id
        )
        resolved_image = f"{image_repository}:{clean_tag}"
        deployment = self.repository.create_deployment(
            project_id=project_id,
            service_id=service_id,
            environment_name=service_environment.environment_name,
            target_agent_id=service_environment.agent_id,
            container_name=service_environment.container_name,
            image_tag=clean_tag,
            resolved_image=resolved_image,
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
            service.image_repository_id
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



