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



class ProjectService:
    def __init__(
        self,
        repository: ProjectRepository,
        environment_repository: ProjectEnvironmentRepository,
    ) -> None:
        self.repository = repository
        self.environment_repository = environment_repository

    def list_projects(self) -> List[Project]:
        return self.repository.list_projects()

    def get_project(self, project_id: str) -> Optional[Project]:
        return self.repository.get_project(project_id)

    def create_project(self, name: str, description: str = "") -> Project:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("project name is required")
        project = Project(
            id=str(uuid.uuid4()),
            name=clean_name,
            slug=slugify_name(clean_name),
            description=description.strip(),
        )
        saved = self.repository.save_project(project)
        self.environment_repository.save_environment(
            ProjectEnvironment(
                id=str(uuid.uuid4()),
                project_id=saved.id,
                name="dev",
                is_default=True,
            )
        )
        return saved

    def update_project(
        self,
        project_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
    ) -> Project:
        project = self.repository.get_project(project_id)
        if project is None:
            raise KeyError("project not found")
        if name is not None:
            clean_name = name.strip()
            if not clean_name:
                raise ValueError("project name is required")
            project.name = clean_name
        if description is not None:
            project.description = description.strip()
        return self.repository.save_project(project)

    def delete_project(self, project_id: str) -> bool:
        return self.repository.delete_project(project_id)


class ProjectEnvironmentService:
    def __init__(
        self,
        repository: ProjectEnvironmentRepository,
        project_repository: ProjectRepository,
        on_environment_created: Callable[[str, str], None] | None = None,
    ) -> None:
        self.repository = repository
        self.project_repository = project_repository
        self.on_environment_created = on_environment_created

    def list_environments(self, project_id: str) -> List[ProjectEnvironment]:
        self._require_project(project_id)
        return self.repository.list_environments(project_id)

    def get_default_environment(self, project_id: str) -> ProjectEnvironment:
        self._require_project(project_id)
        environment = self.repository.get_default_environment(project_id)
        if environment is None:
            raise ValueError("project default environment is required")
        return environment

    def create_environment(self, project_id: str, name: str) -> ProjectEnvironment:
        self._require_project(project_id)
        clean_name = slugify_name(name)
        if self.repository.get_environment(project_id, clean_name) is not None:
            raise ValueError("project environment already exists")
        saved = self.repository.save_environment(
            ProjectEnvironment(
                id=str(uuid.uuid4()),
                project_id=project_id,
                name=clean_name,
                is_default=False,
            )
        )
        if self.on_environment_created is not None:
            self.on_environment_created(project_id, saved.name)
        return saved

    def set_default_environment(self, project_id: str, name: str) -> ProjectEnvironment:
        self._require_project(project_id)
        environment = self.repository.get_environment(project_id, slugify_name(name))
        if environment is None:
            raise KeyError("project environment not found")
        environment.is_default = True
        return self.repository.save_environment(environment)

    def delete_environment(self, project_id: str, name: str) -> bool:
        environment = self.repository.get_environment(project_id, slugify_name(name))
        if environment is None:
            return False
        if environment.is_default:
            raise ValueError("default environment cannot be deleted")
        return self.repository.delete_environment(project_id, environment.name)

    def _require_project(self, project_id: str) -> None:
        if self.project_repository.get_project(project_id) is None:
            raise KeyError("project not found")


class ProjectNetworkService:
    def __init__(
        self,
        repository: ProjectNetworkRepository,
        project_repository: ProjectRepository,
        environment_repository: ProjectEnvironmentRepository | None = None,
    ) -> None:
        self.repository = repository
        self.project_repository = project_repository
        self.environment_repository = environment_repository

    def list_networks(self, project_id: str) -> List[ProjectNetwork]:
        self._require_project(project_id)
        return self.repository.list_networks(project_id)

    def get_network(self, project_id: str, network_id: str) -> Optional[ProjectNetwork]:
        network = self.repository.get_network(network_id)
        if network is None or network.project_id != project_id:
            return None
        return network

    def create_network(self, project_id: str, name: str, docker_name: str | None = None):
        project = self._require_project(project_id)
        if docker_name is not None:
            network = ProjectNetwork(
                id=str(uuid.uuid4()),
                project_id=project_id,
                name=self._clean_name(name),
                docker_name=self._clean_docker_name(docker_name),
                environment_name="dev",
                driver="bridge",
            )
            self._ensure_docker_name_available(network.docker_name)
            return self.repository.save_network(network)
        if self.environment_repository is None:
            raise ValueError("project environment repository is required")
        clean_name = slugify_name(name)
        environments = self.environment_repository.list_environments(project_id)
        if not environments:
            raise ValueError("project environment is required")
        created: List[ProjectNetwork] = []
        for environment in environments:
            if self.repository.find_by_logical_name(project_id, environment.name, clean_name) is not None:
                raise ValueError("project network already exists")
            network = ProjectNetwork(
                id=str(uuid.uuid4()),
                project_id=project_id,
                environment_name=environment.name,
                name=clean_name,
                docker_name=make_network_docker_name(project.slug, environment.name, clean_name),
                driver="bridge",
            )
            created.append(self.repository.save_network(network))
        return created

    def ensure_environment_networks(self, project_id: str, environment_name: str) -> None:
        project = self._require_project(project_id)
        for name in self.repository.list_logical_names(project_id):
            if self.repository.find_by_logical_name(project_id, environment_name, name) is not None:
                continue
            self.repository.save_network(
                ProjectNetwork(
                    id=str(uuid.uuid4()),
                    project_id=project_id,
                    environment_name=environment_name,
                    name=name,
                    docker_name=make_network_docker_name(project.slug, environment_name, name),
                    driver="bridge",
                )
            )

    def create_legacy_network(self, project_id: str, name: str, docker_name: str) -> ProjectNetwork:
        self._require_project(project_id)
        network = ProjectNetwork(
            id=str(uuid.uuid4()),
            project_id=project_id,
            name=self._clean_name(name),
            docker_name=self._clean_docker_name(docker_name),
            environment_name="dev",
            driver="bridge",
        )
        self._ensure_docker_name_available(network.docker_name)
        return self.repository.save_network(network)

    def update_network(
        self,
        project_id: str,
        network_id: str,
        name: str,
        docker_name: str,
    ) -> ProjectNetwork:
        network = self.get_network(project_id, network_id)
        if network is None:
            raise KeyError("project network not found")
        next_docker_name = self._clean_docker_name(docker_name)
        existing = self.repository.find_by_docker_name(next_docker_name)
        if existing is not None and existing.id != network.id:
            raise ValueError("docker network name already exists")
        network.name = self._clean_name(name)
        network.docker_name = next_docker_name
        network.driver = "bridge"
        return self.repository.save_network(network)

    def delete_network(self, project_id: str, network_id: str) -> bool:
        network = self.get_network(project_id, network_id)
        if network is None:
            return False
        if self.repository.count_services(network.id):
            raise ValueError("project network is used by service")
        return self.repository.delete_network(network.id)

    def _require_project(self, project_id: str) -> Project:
        project = self.project_repository.get_project(project_id)
        if project is None:
            raise KeyError("project not found")
        return project

    def _clean_name(self, value: str) -> str:
        clean = str(value or "").strip()
        if not clean:
            raise ValueError("network name is required")
        return clean

    def _clean_docker_name(self, value: str) -> str:
        clean = str(value or "").strip()
        if not clean:
            raise ValueError("docker network name is required")
        return clean

    def _ensure_docker_name_available(self, docker_name: str) -> None:
        if self.repository.find_by_docker_name(docker_name) is not None:
            raise ValueError("docker network name already exists")



