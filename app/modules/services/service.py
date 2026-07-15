from __future__ import annotations

import uuid
import re
from typing import TYPE_CHECKING, Callable, Dict, List, Mapping, Optional

import yaml

from ..image_builds.domain import SUPPORTED_BUILD_PLATFORMS
from ..projects.domain import Project
from ..projects.repository import ProjectEnvironmentRepository, ProjectNetworkRepository, ProjectRepository
from .domain import DockerService, ServiceEnvironment
from .repository import ServiceEnvironmentRepository, ServiceRepository
from ...shared.utils import utcnow

if TYPE_CHECKING:
    from ..image_registries.service import ImageRegistryService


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

def _parse_compose_ports(value: object) -> List[Dict[str, int]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError("docker compose ports must be a list")

    ports: List[Dict[str, int]] = []
    for item in value:
        if isinstance(item, str):
            main = item.strip().split("/", 1)[0]
            parts = main.rsplit(":", 2)
            host_port = parts[-2] if len(parts) > 1 else parts[-1]
            container_port = parts[-1]
        elif isinstance(item, Mapping):
            target = item.get("target")
            published = item.get("published")
            if target is None:
                raise ValueError("docker compose port target is required")
            host_port = published if published is not None else target
            container_port = target
        else:
            raise ValueError("docker compose ports must contain strings or mappings")
        try:
            ports.append({
                "host_port": int(host_port),
                "container_port": int(container_port),
            })
        except (TypeError, ValueError) as exc:
            raise ValueError("docker compose ports must be numeric") from exc
    return ports


def _parse_compose_environment(value: object) -> List[Dict[str, object]]:
    if value is None:
        return []
    if isinstance(value, Mapping):
        return [
            {
                "key": str(key),
                "value": "" if item is None else str(item),
                "sensitive": False,
                "note": None,
            }
            for key, item in value.items()
        ]
    if not isinstance(value, list):
        raise ValueError("docker compose environment must be a list or mapping")

    env: List[Dict[str, object]] = []
    for item in value:
        text = str(item)
        key, separator, item_value = text.partition("=")
        if not key:
            raise ValueError("docker compose environment variable name is required")
        env.append({
            "key": key,
            "value": item_value if separator else "",
            "sensitive": False,
            "note": None,
        })
    return env


def normalize_port_mappings(
    value: object,
    existing_mappings: object = None,
) -> List[Dict[str, object]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError("port mappings must be a list")

    existing_by_id = {
        str(mapping.get("id")): mapping
        for mapping in list(existing_mappings or [])
        if isinstance(mapping, Mapping) and mapping.get("id")
    }
    mappings: List[Dict[str, object]] = []
    endpoints: set[tuple[int, int]] = set()
    for raw_mapping in value:
        if not isinstance(raw_mapping, Mapping):
            raise ValueError("port mapping must be an object")
        try:
            host_port = int(raw_mapping.get("host_port") or 0)
            container_port = int(raw_mapping.get("container_port") or 0)
        except (TypeError, ValueError) as exc:
            raise ValueError("port mapping ports must be numeric") from exc
        if not 1 <= host_port <= 65535 or not 1 <= container_port <= 65535:
            raise ValueError("port mapping ports must be between 1 and 65535")
        endpoint = (host_port, container_port)
        if endpoint in endpoints:
            raise ValueError(f"duplicate port mapping: {host_port}:{container_port}")

        mapping_id = str(raw_mapping.get("id") or "").strip()
        existing = existing_by_id.get(mapping_id)
        normalized = {
            "host_port": host_port,
            "container_port": container_port,
        }
        if existing is not None:
            changed = any(existing.get(field) != normalized[field] for field in normalized)
            mappings.append({
                "id": mapping_id,
                **normalized,
                "created_at": str(existing.get("created_at") or utcnow().isoformat()),
                "updated_at": utcnow().isoformat() if changed else str(existing.get("updated_at") or utcnow().isoformat()),
            })
        else:
            now = utcnow().isoformat()
            mappings.append({
                "id": str(uuid.uuid4()),
                **normalized,
                "created_at": now,
                "updated_at": now,
            })
        endpoints.add(endpoint)
    return mappings


def copy_port_mappings(value: List[Dict[str, object]]) -> List[Dict[str, object]]:
    return [
        {
            "host_port": mapping.get("host_port"),
            "container_port": mapping.get("container_port"),
        }
        for mapping in value
    ]


def normalize_environment_variables(
    value: object,
    existing_variables: object = None,
) -> List[Dict[str, object]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError("environment variables must be a list")

    existing_by_id = {
        str(variable.get("id")): variable
        for variable in list(existing_variables or [])
        if isinstance(variable, Mapping) and variable.get("id")
    }
    variables: List[Dict[str, object]] = []
    keys: set[str] = set()
    for raw_variable in value:
        if not isinstance(raw_variable, Mapping):
            raise ValueError("environment variable must be an object")
        key = str(raw_variable.get("key") or "").strip()
        if not key:
            raise ValueError("environment variable name is required")
        if len(key) > 256:
            raise ValueError("environment variable name must be at most 256 characters")
        if key in keys:
            raise ValueError(f"duplicate environment variable: {key}")
        note_value = raw_variable.get("note")
        note = str(note_value).strip() if note_value is not None else ""
        if len(note) > 500:
            raise ValueError("environment variable note must be at most 500 characters")
        variable_id = str(raw_variable.get("id") or "").strip()
        existing = existing_by_id.get(variable_id)
        normalized = {
            "key": key,
            "value": str(raw_variable.get("value") or ""),
            "sensitive": bool(raw_variable.get("sensitive") or False),
            "note": note or None,
        }
        if existing is not None:
            changed = any(existing.get(field) != normalized[field] for field in normalized)
            variables.append({
                "id": variable_id,
                **normalized,
                "created_at": str(existing.get("created_at") or utcnow().isoformat()),
                "updated_at": utcnow().isoformat() if changed else str(existing.get("updated_at") or utcnow().isoformat()),
            })
        elif variable_id and raw_variable.get("created_at") and raw_variable.get("updated_at"):
            variables.append({
                "id": variable_id,
                **normalized,
                "created_at": str(raw_variable["created_at"]),
                "updated_at": str(raw_variable["updated_at"]),
            })
        else:
            now = utcnow().isoformat()
            variables.append({
                "id": str(uuid.uuid4()),
                **normalized,
                "created_at": now,
                "updated_at": now,
            })
        keys.add(key)
    return variables


def copy_environment_variables(value: List[Dict[str, object]]) -> List[Dict[str, object]]:
    return [
        {
            "key": variable.get("key"),
            "value": variable.get("value"),
            "sensitive": variable.get("sensitive", False),
            "note": variable.get("note"),
        }
        for variable in value
    ]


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
            ports=normalize_port_mappings(values.get("ports")),
            env=normalize_environment_variables(values.get("env")),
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
                    "enabled": True,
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
                self.enable_environment(
                    project_id,
                    saved.id,
                    environment_name,
                    agent_id=agent_id,
                )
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
            if key == "ports":
                service.ports = normalize_port_mappings(value, service.ports)
            elif key in {"volumes", "network_ids"}:
                setattr(service, key, list(value or []))
            elif key == "env":
                service.env = normalize_environment_variables(value, service.env)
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
        saved = self.repository.save_service(service)
        self._sync_service_environment_networks(saved)
        return self._attach_service_details(saved)

    def delete_service(self, project_id: str, service_id: str) -> bool:
        service = self.get_service(project_id, service_id)
        if service is None:
            return False
        return self.repository.delete_service(service_id)

    def enable_environment(
        self,
        project_id: str,
        service_id: str,
        environment_name: str,
        agent_id: str,
        import_variables_from_environment_name: str | None = None,
    ) -> ServiceEnvironment:
        project = self._require_project(project_id)
        service = self.repository.get_service(service_id)
        if service is None or service.project_id != project_id:
            raise KeyError("service not found")
        clean_agent_id = str(agent_id or "").strip()
        if not clean_agent_id:
            raise ValueError("agent is required")
        target_environment = self.environment_repository.get_environment(project_id, slugify_name(environment_name))
        if target_environment is None:
            raise KeyError("project environment not found")
        default_environment = self.environment_repository.get_default_environment(project_id)
        if default_environment is None:
            raise ValueError("project default environment is required")

        imported_variables: List[Dict[str, object]] | None = None
        if import_variables_from_environment_name:
            source_environment = self.service_environment_repository.get_environment(
                service_id,
                slugify_name(import_variables_from_environment_name),
            )
            if source_environment is None or not source_environment.enabled:
                raise ValueError("source environment is required")
            if source_environment.environment_name == target_environment.name:
                raise ValueError("source environment must be different from target environment")
            imported_variables = copy_environment_variables(source_environment.env)

        existing = self.service_environment_repository.get_environment(service_id, target_environment.name)
        if existing is not None:
            existing.enabled = True
            existing.agent_id = clean_agent_id
            if imported_variables is not None:
                existing.env = normalize_environment_variables(imported_variables, existing.env)
            self._apply_service_networks_to_environment(service, existing)
            self._validate_service_environment(existing)
            return self.service_environment_repository.save_environment(existing)
        source = self.service_environment_repository.get_environment(service_id, default_environment.name)
        if source is None:
            raise ValueError("service default environment is required")
        copy = ServiceEnvironment(
            id=str(uuid.uuid4()),
            project_id=project_id,
            service_id=service_id,
            environment_name=target_environment.name,
            agent_id=clean_agent_id,
            container_base_name=source.container_base_name,
            container_name=make_container_name(project.slug, target_environment.name, source.container_base_name),
            ports=normalize_port_mappings(copy_port_mappings(source.ports)),
            env=(
                copy_environment_variables(imported_variables)
                if imported_variables is not None
                else copy_environment_variables(source.env)
            ),
            volumes=list(source.volumes),
            memory_limit_mb=source.memory_limit_mb,
            cpu_limit=source.cpu_limit,
            restart_policy=source.restart_policy,
            enabled=True,
        )
        self._apply_service_networks_to_environment(service, copy)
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
            elif key == "ports":
                environment.ports = normalize_port_mappings(value, environment.ports)
            elif key == "volumes":
                setattr(environment, key, list(value or []))
            elif key == "env":
                environment.env = normalize_environment_variables(value, environment.env)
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
        self._apply_service_networks_to_environment(service, environment)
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
        if environment.environment_name == "production":
            raise ValueError("production service environment cannot be deleted")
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
            ports=normalize_port_mappings(values.get("ports")),
            env=normalize_environment_variables(values.get("env")),
            volumes=list(values.get("volumes") or []),
            memory_limit_mb=int(values.get("memory_limit_mb") or 1024),
            cpu_limit=float(values.get("cpu_limit") or 2),
            restart_policy=str(values.get("restart_policy") or "unless-stopped").strip(),
            enabled=True,
        )
        self._apply_service_networks_to_environment(service, environment)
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
        environment.env = normalize_environment_variables(environment.env, environment.env)
        environment.remark = environment.remark.strip()
        if len(environment.remark) > 100:
            raise ValueError("environment remark must be at most 100 characters")
        if environment.memory_limit_mb < 1:
            raise ValueError("memory limit must be at least 1 MB")
        if environment.cpu_limit <= 0:
            raise ValueError("cpu limit must be greater than 0")
        if any(network.environment_name != environment.environment_name for network in environment.networks):
            raise ValueError("service environment network does not match environment")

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
        service.env = normalize_environment_variables(service.env, service.env)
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
        logical_names = [network.name for network in networks]
        if len(logical_names) != len(set(logical_names)):
            raise ValueError("duplicate logical project network")
        service.network_ids = cleaned_network_ids
        service.networks = networks

    def _apply_service_networks_to_environment(
        self,
        service: DockerService,
        environment: ServiceEnvironment,
    ) -> None:
        resolved: List[ProjectNetwork] = []
        for logical_network in service.networks:
            network = self.network_repository.find_by_logical_name(
                service.project_id,
                environment.environment_name,
                logical_network.name,
            )
            if network is None:
                raise KeyError("project environment network not found")
            resolved.append(network)
        environment.networks = resolved
        environment.network_ids = [network.id for network in resolved]

    def _sync_service_environment_networks(self, service: DockerService) -> None:
        for environment in self.service_environment_repository.list_environments(service.id):
            self._apply_service_networks_to_environment(service, environment)
            self._validate_service_environment(environment)
            self.service_environment_repository.save_environment(environment)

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
        service.default_environment_name = default_environment.name if default_environment else "production"
        return service
