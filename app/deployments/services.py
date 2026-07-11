from __future__ import annotations

import uuid
import re
from typing import TYPE_CHECKING, Callable, Dict, List, Mapping, Optional

import yaml

from .domain import (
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
from .repositories import (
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


class ServiceService:
    def __init__(
        self,
        repository: ServiceRepository,
        project_repository: ProjectRepository,
        environment_repository: ProjectEnvironmentRepository,
        service_environment_repository: ServiceEnvironmentRepository,
        agent_exists: Callable[[str], bool],
        image_registry_service: ImageRegistryService,
        network_repository: ProjectNetworkRepository,
    ) -> None:
        self.repository = repository
        self.project_repository = project_repository
        self.environment_repository = environment_repository
        self.service_environment_repository = service_environment_repository
        self.agent_exists = agent_exists
        self.image_registry_service = image_registry_service
        self.network_repository = network_repository

    def list_services(self, project_id: str) -> List[DockerService]:
        self._require_project(project_id)
        return [self._attach_service_details(service) for service in self.repository.list_services(project_id)]

    def get_service(self, project_id: str, service_id: str) -> Optional[DockerService]:
        service = self.repository.get_service(service_id)
        if service is None or service.project_id != project_id:
            return None
        return self._attach_service_details(service)

    def create_service(self, project_id: str, **values: object) -> DockerService:
        project = self._require_project(project_id)
        default_environment = self.environment_repository.get_default_environment(project_id)
        if default_environment is None:
            raise ValueError("project default environment is required")
        environment_configs = self._normalize_environment_configs(
            values.get("environment_configs"),
        )
        if not environment_configs:
            raise ValueError("at least one service environment is required")
        agent_id = str(
            values.get("agent_id")
            or values.get("default_agent_id")
            or environment_configs.get(default_environment.name, {}).get("agent_id")
            or next(
                (config["agent_id"] for config in environment_configs.values() if config.get("agent_id")),
                "",
            )
        ).strip()
        container_base_name = str(
            values.get("container_base_name") or values.get("container_name") or values.get("name") or ""
        ).strip()
        service = DockerService(
            id=str(uuid.uuid4()),
            project_id=project_id,
            name=str(values.get("name") or "").strip(),
            default_agent_id=agent_id,
            container_name=container_base_name,
            image_repository_id=str(values.get("image_repository_id") or "").strip(),
            build_enabled=bool(values.get("build_enabled") or False),
            build_agent_id=str(values.get("build_agent_id") or "").strip(),
            github_installation_id=int(values.get("github_installation_id") or 0),
            github_repository_id=int(values.get("github_repository_id") or 0),
            github_repository_full_name=str(values.get("github_repository_full_name") or "").strip(),
            default_git_branch=str(values.get("default_git_branch") or "main").strip() or "main",
            dockerfile_path=str(values.get("dockerfile_path") or "Dockerfile").strip() or "Dockerfile",
            build_context_dir=str(values.get("build_context_dir") or ".").strip() or ".",
            multi_platform_build_enabled=bool(
                values.get("multi_platform_build_enabled") or False
            ),
            build_platforms=list(values.get("build_platforms") or []),
            build_timeout_minutes=int(values.get("build_timeout_minutes") or 10),
            ports=list(values.get("ports") or []),
            env=dict(values.get("env") or {}),
            volumes=list(values.get("volumes") or []),
            network_ids=[str(item).strip() for item in list(values.get("network_ids") or [])],
            memory_limit_mb=int(values.get("memory_limit_mb") or 1024),
            cpu_limit=float(values.get("cpu_limit") or 2),
            restart_policy=str(values.get("restart_policy") or "unless-stopped").strip(),
            health_check_port=int(values.get("health_check_port") or 0),
            health_check_path=str(values.get("health_check_path") or "/").strip(),
            health_check_timeout_seconds=int(values.get("health_check_timeout_seconds") or 5),
            health_check_interval_seconds=int(values.get("health_check_interval_seconds") or 2),
            health_check_retries=int(values.get("health_check_retries") or 5),
        )
        self._validate_service(service)
        saved = self.repository.save_service(service)
        self.service_environment_repository.save_environment(
            self._build_service_environment(
                project=project,
                service=saved,
                environment_name=default_environment.name,
                values={
                    **values,
                    "agent_id": environment_configs.get(default_environment.name, {}).get("agent_id") or agent_id,
                    "container_base_name": container_base_name,
                    "enabled": default_environment.name in environment_configs,
                },
            )
        )
        configured_environment_names = list(environment_configs)
        for environment_name in dict.fromkeys([default_environment.name, *configured_environment_names]):
            if environment_name == default_environment.name:
                continue
            config = environment_configs.get(environment_name, {})
            if config:
                target_environment = self.environment_repository.get_environment(project_id, environment_name)
                if target_environment is None:
                    raise KeyError("project environment not found")
                self.service_environment_repository.save_environment(
                    self._build_service_environment(
                        project=project,
                        service=saved,
                        environment_name=target_environment.name,
                        values={
                            **values,
                            "agent_id": config.get("agent_id") or agent_id,
                            "container_base_name": container_base_name,
                            "network_ids": [],
                        },
                    )
                )
            else:
                self.enable_environment(project_id, saved.id, environment_name)
        return self._attach_service_details(saved)

    def update_service(
        self,
        project_id: str,
        service_id: str,
        **values: object,
    ) -> DockerService:
        service = self.get_service(project_id, service_id)
        if service is None:
            raise KeyError("service not found")
        for key, value in values.items():
            if value is None:
                continue
            if key in {"ports", "volumes", "network_ids"}:
                setattr(service, key, list(value or []))
            elif key == "env":
                setattr(service, key, dict(value or {}))
            elif hasattr(service, key):
                setattr(service, key, value)
        service.name = service.name.strip()
        service.default_agent_id = service.default_agent_id.strip()
        service.container_name = service.container_name.strip()
        service.image_repository_id = service.image_repository_id.strip()
        service.build_enabled = bool(service.build_enabled)
        service.build_agent_id = service.build_agent_id.strip()
        service.github_installation_id = int(service.github_installation_id or 0)
        service.github_repository_id = int(service.github_repository_id or 0)
        service.github_repository_full_name = service.github_repository_full_name.strip().strip("/")
        service.default_git_branch = service.default_git_branch.strip() or "main"
        service.dockerfile_path = service.dockerfile_path.strip() or "Dockerfile"
        service.build_context_dir = service.build_context_dir.strip() or "."
        service.multi_platform_build_enabled = bool(service.multi_platform_build_enabled)
        service.build_platforms = list(dict.fromkeys(service.build_platforms or []))
        service.build_timeout_minutes = int(service.build_timeout_minutes or 10)
        if not service.multi_platform_build_enabled:
            service.build_platforms = []
        service.network_ids = [str(item).strip() for item in list(service.network_ids or [])]
        service.memory_limit_mb = int(service.memory_limit_mb or 0)
        service.cpu_limit = float(service.cpu_limit or 0)
        service.restart_policy = service.restart_policy.strip() or "unless-stopped"
        service.health_check_path = self._normalize_health_check_path(service.health_check_path)
        self._validate_service(service)
        return self._attach_service_details(self.repository.save_service(service))

    def delete_service(self, project_id: str, service_id: str) -> bool:
        service = self.get_service(project_id, service_id)
        if service is None:
            return False
        return self.repository.delete_service(service_id)

    def enable_environment(self, project_id: str, service_id: str, environment_name: str) -> ServiceEnvironment:
        project = self._require_project(project_id)
        service = self.repository.get_service(service_id)
        if service is None or service.project_id != project_id:
            raise KeyError("service not found")
        target_environment = self.environment_repository.get_environment(project_id, slugify_name(environment_name))
        if target_environment is None:
            raise KeyError("project environment not found")
        existing = self.service_environment_repository.get_environment(service_id, target_environment.name)
        if existing is not None:
            existing.enabled = True
            return self.service_environment_repository.save_environment(existing)
        default_environment = self.environment_repository.get_default_environment(project_id)
        if default_environment is None:
            raise ValueError("project default environment is required")
        source = self.service_environment_repository.get_environment(service_id, default_environment.name)
        if source is None:
            raise ValueError("service default environment is required")
        copy = ServiceEnvironment(
            id=str(uuid.uuid4()),
            project_id=project_id,
            service_id=service_id,
            environment_name=target_environment.name,
            agent_id=source.agent_id,
            container_base_name=source.container_base_name,
            container_name=make_container_name(project.slug, target_environment.name, source.container_base_name),
            ports=list(source.ports),
            env=dict(source.env),
            volumes=list(source.volumes),
            network_ids=[],
            memory_limit_mb=source.memory_limit_mb,
            cpu_limit=source.cpu_limit,
            restart_policy=source.restart_policy,
            enabled=bool(values.get("enabled", True)),
        )
        self._validate_service_environment(copy)
        return self.service_environment_repository.save_environment(copy)

    def update_environment(
        self,
        project_id: str,
        service_id: str,
        environment_name: str,
        **values: object,
    ) -> ServiceEnvironment:
        project = self._require_project(project_id)
        service = self.repository.get_service(service_id)
        if service is None or service.project_id != project_id:
            raise KeyError("service not found")
        environment = self.service_environment_repository.get_environment(
            service_id,
            slugify_name(environment_name),
        )
        if environment is None:
            raise KeyError("service environment not found")
        for key, value in values.items():
            if value is None:
                continue
            if key == "agent_id":
                environment.agent_id = str(value or "").strip()
            elif key == "container_base_name":
                environment.container_base_name = str(value or "").strip()
            elif key in {"ports", "volumes", "network_ids"}:
                setattr(environment, key, list(value or []))
            elif key == "env":
                environment.env = dict(value or {})
            elif key == "memory_limit_mb":
                environment.memory_limit_mb = int(value or 0)
            elif key == "cpu_limit":
                environment.cpu_limit = float(value or 0)
            elif key == "restart_policy":
                environment.restart_policy = str(value or "unless-stopped").strip()
            elif key == "remark":
                environment.remark = str(value or "").strip()
        environment.container_name = make_container_name(
            project.slug,
            environment.environment_name,
            environment.container_base_name,
        )
        self._validate_service_environment(environment)
        return self.service_environment_repository.save_environment(environment)

    def delete_environment(self, project_id: str, service_id: str, environment_name: str) -> bool:
        service = self.repository.get_service(service_id)
        if service is None or service.project_id != project_id:
            return False
        environment = self.service_environment_repository.get_environment(
            service_id,
            slugify_name(environment_name),
        )
        if environment is None:
            return False
        default_environment = self.environment_repository.get_default_environment(project_id)
        if default_environment is not None and environment.environment_name == default_environment.name:
            raise ValueError("default service environment cannot be deleted")
        return self.service_environment_repository.delete_environment(environment.id)

    def _require_project(self, project_id: str) -> Project:
        project = self.project_repository.get_project(project_id)
        if project is None:
            raise KeyError("project not found")
        return project

    def _build_service_environment(
        self,
        project: Project,
        service: DockerService,
        environment_name: str,
        values: Mapping[str, object],
    ) -> ServiceEnvironment:
        container_base_name = str(values.get("container_base_name") or service.container_name or service.name).strip()
        environment = ServiceEnvironment(
            id=str(uuid.uuid4()),
            project_id=project.id,
            service_id=service.id,
            environment_name=environment_name,
            agent_id=str(values.get("agent_id") or service.default_agent_id or "").strip(),
            container_base_name=container_base_name,
            container_name=make_container_name(project.slug, environment_name, container_base_name),
            remark=str(values.get("remark") or "").strip(),
            ports=list(values.get("ports") or []),
            env=dict(values.get("env") or {}),
            volumes=list(values.get("volumes") or []),
            network_ids=[str(item).strip() for item in list(values.get("network_ids") or [])],
            memory_limit_mb=int(values.get("memory_limit_mb") or 1024),
            cpu_limit=float(values.get("cpu_limit") or 2),
            restart_policy=str(values.get("restart_policy") or "unless-stopped").strip(),
            enabled=True,
        )
        self._validate_service_environment(environment)
        return environment

    def _normalize_environment_configs(
        self,
        raw_configs: object,
    ) -> dict[str, dict[str, str]]:
        configs: dict[str, dict[str, str]] = {}
        for raw_config in list(raw_configs or []):
            if not isinstance(raw_config, Mapping):
                continue
            environment_name = slugify_name(str(raw_config.get("environment_name") or ""))
            if not environment_name:
                continue
            if not bool(raw_config.get("enabled")):
                continue
            agent_id = str(raw_config.get("agent_id") or "").strip()
            if not agent_id:
                raise ValueError(f"agent is required for {environment_name} environment")
            configs[environment_name] = {"agent_id": agent_id}
        return configs

    def _validate_service_environment(self, environment: ServiceEnvironment) -> None:
        if not environment.environment_name:
            raise ValueError("environment name is required")
        if not environment.agent_id:
            raise ValueError("agent is required")
        if not self.agent_exists(environment.agent_id):
            raise ValueError("unknown agent")
        if not environment.container_base_name:
            raise ValueError("container base name is required")
        environment.remark = environment.remark.strip()
        if len(environment.remark) > 100:
            raise ValueError("environment remark must be at most 100 characters")
        if environment.memory_limit_mb < 1:
            raise ValueError("memory limit must be at least 1 MB")
        if environment.cpu_limit <= 0:
            raise ValueError("cpu limit must be greater than 0")
        cleaned_network_ids = [network_id for network_id in environment.network_ids if network_id]
        if len(cleaned_network_ids) != len(set(cleaned_network_ids)):
            raise ValueError("duplicate project network")
        networks: List[ProjectNetwork] = []
        for network_id in cleaned_network_ids:
            network = self.network_repository.get_network(network_id)
            if network is None:
                raise KeyError("project network not found")
            if network.project_id != environment.project_id:
                raise ValueError("project network does not belong to project")
            networks.append(network)
        environment.network_ids = cleaned_network_ids
        environment.networks = networks

    def _validate_service(self, service: DockerService) -> None:
        if not service.name:
            raise ValueError("service name is required")
        if not service.default_agent_id:
            raise ValueError("default agent is required")
        if not self.agent_exists(service.default_agent_id):
            raise ValueError("unknown default agent")
        if not service.container_name:
            raise ValueError("container name is required")
        if not service.image_repository_id:
            raise ValueError("image repository is required")
        self.image_registry_service.get_repository(service.image_repository_id)
        if service.build_enabled:
            if not service.build_agent_id:
                raise ValueError("build agent is required")
            if not self.agent_exists(service.build_agent_id):
                raise ValueError("unknown build agent")
            if service.github_installation_id <= 0:
                raise ValueError("GitHub App installation is required")
            if service.github_repository_id <= 0 or "/" not in service.github_repository_full_name:
                raise ValueError("GitHub repository binding is required")
            if not service.default_git_branch:
                raise ValueError("default git branch is required")
            if not service.dockerfile_path:
                raise ValueError("dockerfile path is required")
            if not service.build_context_dir:
                raise ValueError("build context directory is required")
        if not 1 <= service.build_timeout_minutes <= 60:
            raise ValueError("build timeout must be between 1 and 60 minutes")
        if service.multi_platform_build_enabled:
            service.build_platforms = list(dict.fromkeys(service.build_platforms or []))
            if not service.build_platforms:
                raise ValueError("at least one build platform is required")
            unsupported = [
                platform
                for platform in service.build_platforms
                if platform not in SUPPORTED_BUILD_PLATFORMS
            ]
            if unsupported:
                raise ValueError(f"unsupported build platform: {unsupported[0]}")
        else:
            service.build_platforms = []
        service.health_check_path = self._normalize_health_check_path(service.health_check_path)
        if service.health_check_port < 0:
            raise ValueError("health check port must not be negative")
        if service.health_check_timeout_seconds <= 0:
            raise ValueError("health check timeout must be positive")
        if service.health_check_interval_seconds < 0:
            raise ValueError("health check interval must not be negative")
        if service.health_check_retries <= 0:
            raise ValueError("health check retries must be positive")
        if service.memory_limit_mb < 1:
            raise ValueError("memory limit must be at least 1 MB")
        if service.cpu_limit <= 0:
            raise ValueError("cpu limit must be greater than 0")
        cleaned_network_ids = [network_id for network_id in service.network_ids if network_id]
        if len(cleaned_network_ids) != len(set(cleaned_network_ids)):
            raise ValueError("duplicate project network")
        networks: List[ProjectNetwork] = []
        for network_id in cleaned_network_ids:
            network = self.network_repository.get_network(network_id)
            if network is None:
                raise KeyError("project network not found")
            if network.project_id != service.project_id:
                raise ValueError("project network does not belong to project")
            networks.append(network)
        service.network_ids = cleaned_network_ids
        service.networks = networks

    def _normalize_health_check_path(self, path: str) -> str:
        cleaned = str(path or "/").strip() or "/"
        return cleaned if cleaned.startswith("/") else f"/{cleaned}"

    def _attach_image_repository(self, service: DockerService) -> DockerService:
        service.image_repository = self.image_registry_service.resolve_repository_full_name(
            service.image_repository_id
        )
        return service

    def _attach_service_details(self, service: DockerService) -> DockerService:
        self._attach_image_repository(service)
        service.environments = self.service_environment_repository.list_environments(service.id)
        service.project_environments = self.environment_repository.list_environments(service.project_id)
        default_environment = self.environment_repository.get_default_environment(service.project_id)
        service.default_environment_name = default_environment.name if default_environment else "dev"
        return service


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
            status="Running",
        )
        deployment.started_at = utcnow()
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


class ImageBuildService:
    def __init__(
        self,
        repository: ImageBuildRepository,
        service_repository: ServiceRepository,
        project_repository: ProjectRepository,
        runner,
        agent_online: Callable[[str], bool],
        image_registry_service: ImageRegistryService,
        github_credentials=None,
        build_number_store=None,
    ) -> None:
        from .redis_store import InMemoryBuildNumberStore

        self.repository = repository
        self.service_repository = service_repository
        self.project_repository = project_repository
        self.runner = runner
        self.agent_online = agent_online
        self.image_registry_service = image_registry_service
        self.github_credentials = github_credentials
        self.build_number_store = build_number_store or InMemoryBuildNumberStore()

    def list_builds(
        self,
        project_id: str,
        service_id: str,
        page: int = 1,
        page_size: int = 10,
    ) -> ImageBuildPage:
        normalized_page = max(1, page)
        normalized_page_size = min(100, max(1, page_size))
        offset = (normalized_page - 1) * normalized_page_size
        return ImageBuildPage(
            items=self.repository.list_builds(
                project_id,
                service_id,
                offset=offset,
                limit=normalized_page_size,
            ),
            total=self.repository.count_builds(project_id, service_id),
            page=normalized_page,
            page_size=normalized_page_size,
        )

    def get_build(self, build_id: str) -> Optional[ImageBuild]:
        return self.repository.get_build(build_id)

    async def list_remote_branches(self, project_id: str, service_id: str) -> List[ImageBuildBranch]:
        service = self._require_buildable_service(project_id, service_id)
        if not self.agent_online(service.build_agent_id):
            raise ValueError("agent is offline")
        credential = self._issue_github_credential(service)
        return await self.runner.list_remote_branches(
            service.build_agent_id, credential.clone_url, credential.token
        )

    def start_build(
        self,
        project_id: str,
        service_id: str,
        git_branch: str,
        image_tag: str = "",
        tag_mode: str = "Manual",
        commit_sha: str = "",
    ) -> ImageBuild:
        service = self._require_buildable_service(project_id, service_id)

        clean_branch = git_branch.strip()
        clean_tag_mode = tag_mode.strip() or "Manual"
        clean_tag = image_tag.strip()
        clean_commit = commit_sha.strip()
        if not clean_branch:
            raise ValueError("git branch is required")
        if clean_tag_mode not in {"Auto", "Manual"}:
            raise ValueError("unsupported image tag mode")
        build_number = 0
        if clean_tag_mode == "Auto":
            if not clean_commit or set(clean_commit) == {"0"}:
                raise ValueError("commit sha is required")
            build_number = self.build_number_store.next_build_number(
                service.id,
                lambda: self.repository.max_build_number(service.id),
            )
            clean_tag = f"{build_number}-{clean_commit[:7]}"
        elif not clean_tag:
            raise ValueError("image tag is required")
        if "/" in clean_tag or ":" in clean_tag:
            raise ValueError("image tag must not include a repository or ':'")
        if self.repository.find_active(service.build_agent_id, service.id):
            raise ValueError("image build already running for this agent and service")
        if not self.agent_online(service.build_agent_id):
            raise ValueError("agent is offline")

        image_repository = self.image_registry_service.resolve_repository_full_name(
            service.image_repository_id
        )
        resolved_image = f"{image_repository}:{clean_tag}"
        build = self.repository.create_build(
            project_id=project_id,
            service_id=service_id,
            agent_id=service.build_agent_id,
            git_repository=self._github_clone_url(service),
            git_branch=clean_branch,
            build_context_dir=service.build_context_dir,
            image_tag=clean_tag,
            resolved_image=resolved_image,
            multi_platform_build_enabled=service.multi_platform_build_enabled,
            build_platforms=service.build_platforms,
            build_timeout_minutes=service.build_timeout_minutes,
            build_number=build_number,
            commit_sha=clean_commit if clean_tag_mode == "Auto" else "",
            trigger_type="Manual",
            trigger_ref=clean_branch,
            trigger_payload={"tag_mode": clean_tag_mode},
            status="Running",
        )
        build.started_at = utcnow()
        self.repository.save_build(build)
        return build

    def start_auto_build_from_commit(
        self,
        project_id: str,
        service_id: str,
        git_ref: str,
        commit_sha: str,
        trigger_payload: dict,
    ) -> ImageBuild:
        service = self._require_buildable_service(project_id, service_id)
        clean_commit = commit_sha.strip()
        if not clean_commit or set(clean_commit) == {"0"}:
            raise ValueError("commit sha is required")
        if self.repository.find_active(service.build_agent_id, service.id):
            raise ValueError("image build already running for this agent and service")
        if not self.agent_online(service.build_agent_id):
            raise ValueError("agent is offline")

        build_number = self.build_number_store.next_build_number(
            service.id,
            lambda: self.repository.max_build_number(service.id),
        )
        image_tag = f"{build_number}-{clean_commit[:7]}"
        image_repository = self.image_registry_service.resolve_repository_full_name(
            service.image_repository_id
        )
        build = self.repository.create_build(
            project_id=project_id,
            service_id=service_id,
            agent_id=service.build_agent_id,
            git_repository=self._github_clone_url(service),
            git_branch=service.default_git_branch,
            build_context_dir=service.build_context_dir,
            image_tag=image_tag,
            resolved_image=f"{image_repository}:{image_tag}",
            multi_platform_build_enabled=service.multi_platform_build_enabled,
            build_platforms=service.build_platforms,
            build_timeout_minutes=service.build_timeout_minutes,
            build_number=build_number,
            commit_sha=clean_commit,
            trigger_type="GithubWebhook",
            trigger_ref=git_ref,
            trigger_payload=trigger_payload,
            status="Running",
        )
        build.started_at = utcnow()
        self.repository.save_build(build)
        return build

    async def run_build_job(self, build_id: str) -> ImageBuild:
        build = self.repository.get_build(build_id)
        if build is None:
            raise KeyError("image build not found")
        if build.status != "Running":
            return build

        service = self.service_repository.get_service(build.service_id)
        if service is None:
            build.status = "Failed"
            build.finished_at = utcnow()
            build.updated_at = build.finished_at
            self.repository.save_build(build)
            return build
        registry_auth = self.image_registry_service.resolve_repository_runtime_auth(
            service.image_repository_id
        )
        credential = self._issue_github_credential(service)
        try:
            await self.runner.run(
                build,
                service,
                credential.token,
                registry_auth,
                self.repository.save_build,
            )
        except Exception:
            build.status = "Failed"
            raise
        finally:
            build.finished_at = utcnow()
            build.updated_at = build.finished_at
            self.repository.save_build(build)
        return build

    def _require_buildable_service(self, project_id: str, service_id: str) -> DockerService:
        if self.project_repository.get_project(project_id) is None:
            raise KeyError("project not found")
        service = self.service_repository.get_service(service_id)
        if service is None or service.project_id != project_id:
            raise KeyError("service not found")
        if not service.build_enabled:
            raise ValueError("image build is not enabled")
        if not service.build_agent_id:
            raise ValueError("build agent is required")
        if not service.github_installation_id:
            raise ValueError("GitHub App installation is required")
        if not service.github_repository_id or not service.github_repository_full_name:
            raise ValueError("GitHub repository binding is required")
        if not service.build_context_dir:
            raise ValueError("build context directory is required")
        return service

    def _issue_github_credential(self, service: DockerService):
        if self.github_credentials is None:
            raise RuntimeError("GitHub App credential provider is not configured")
        return self.github_credentials.issue_repository_credential(
            service.github_installation_id,
            service.github_repository_id,
            service.github_repository_full_name,
        )

    def _github_clone_url(self, service: DockerService) -> str:
        return f"https://github.com/{service.github_repository_full_name}.git"
