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
        from ..deployments.redis_store import InMemoryBuildNumberStore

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
            status="Pending",
        )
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
            status="Pending",
        )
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
