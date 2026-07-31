from __future__ import annotations

import asyncio
import uuid
import re
from typing import TYPE_CHECKING, Callable, Dict, List, Mapping, Optional

import yaml

from ..projects.domain import Project
from ..projects.repository import ProjectRepository
from ..services.domain import DockerService
from ..services.repository import ServiceRepository
from .domain import ImageBuild, ImageBuildBranch, ImageBuildPage, SUPPORTED_BUILD_PLATFORMS
from .repository import ImageBuildRepository
from ...shared.utils import utcnow

if TYPE_CHECKING:
    from ..image_registries.service import ImageRegistryService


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
        from ...infrastructure.redis import InMemoryBuildNumberStore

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

    async def list_repository_branches(
        self,
        project_id: str,
        service_id: str,
    ) -> List[ImageBuildBranch]:
        service = self._require_github_repository(project_id, service_id)
        if self.github_credentials is None:
            raise RuntimeError("GitHub App credential provider is not configured")
        branches = await asyncio.to_thread(
            self.github_credentials.list_repository_branches,
            service.github_installation_id,
            service.github_repository_id,
            service.github_repository_full_name,
        )
        return sorted(
            (
                ImageBuildBranch(
                    name=item.name,
                    commit_sha=item.commit_sha,
                    short_commit=item.commit_sha[:7],
                )
                for item in branches
            ),
            key=lambda item: item.name.casefold(),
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
            dockerfile_path=service.dockerfile_path,
            build_context_dir=service.build_context_dir,
            image_tag=clean_tag,
            resolved_image=resolved_image,
            github_installation_id=service.github_installation_id,
            github_repository_id=service.github_repository_id,
            github_repository_full_name=service.github_repository_full_name,
            image_repository_id=service.image_repository_id,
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
        delivery_run_id: str | None = None,
        service_override: DockerService | None = None,
        trigger_type: str = "GithubWebhook",
    ) -> ImageBuild:
        service = service_override or self._require_buildable_service(project_id, service_id)
        if service.id != service_id or service.project_id != project_id:
            raise ValueError("delivery service snapshot does not match")
        if not service.build_enabled:
            raise ValueError("image build is not enabled")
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
        image_repository = service.image_repository or (
            self.image_registry_service.resolve_repository_full_name(
                service.image_repository_id
            )
        )
        build = self.repository.create_build(
            project_id=project_id,
            service_id=service_id,
            agent_id=service.build_agent_id,
            git_repository=self._github_clone_url(service),
            git_branch=git_ref.removeprefix("refs/heads/"),
            dockerfile_path=service.dockerfile_path,
            build_context_dir=service.build_context_dir,
            image_tag=image_tag,
            resolved_image=f"{image_repository}:{image_tag}",
            github_installation_id=service.github_installation_id,
            github_repository_id=service.github_repository_id,
            github_repository_full_name=service.github_repository_full_name,
            image_repository_id=service.image_repository_id,
            multi_platform_build_enabled=service.multi_platform_build_enabled,
            build_platforms=service.build_platforms,
            build_timeout_minutes=service.build_timeout_minutes,
            build_number=build_number,
            commit_sha=clean_commit,
            trigger_type=trigger_type,
            trigger_ref=git_ref,
            trigger_payload=trigger_payload,
            delivery_run_id=delivery_run_id,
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

        if build.started_at is None:
            build.started_at = utcnow()
            build.updated_at = build.started_at
            self.repository.save_build(build)

        service = self.service_repository.get_service(build.service_id)
        if service is None and build.trigger_type != "GithubWebhook":
            build.status = "Failed"
            build.finished_at = utcnow()
            build.updated_at = build.finished_at
            self.repository.save_build(build)
            return build
        repository_id = build.image_repository_id or (
            service.image_repository_id if service is not None else ""
        )
        registry_auth = self.image_registry_service.resolve_repository_runtime_auth(
            repository_id
        )
        credential = self._issue_build_credential(build, service)
        try:
            await self.runner.run(
                build,
                service or DockerService(
                    id=build.service_id,
                    project_id=build.project_id,
                    name="",
                    image_repository_id=repository_id,
                    dockerfile_path=build.dockerfile_path,
                ),
                credential.token,
                registry_auth,
                self.repository.save_build,
            )
            if build.status == "Succeeded":
                build.image_digest = await asyncio.to_thread(
                    self.image_registry_service.resolve_tag_digest,
                    repository_id,
                    build.image_tag,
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
        service = self._require_github_repository(project_id, service_id)
        if not service.build_agent_id:
            raise ValueError("build agent is required")
        if not service.build_context_dir:
            raise ValueError("build context directory is required")
        return service

    def _require_github_repository(self, project_id: str, service_id: str) -> DockerService:
        if self.project_repository.get_project(project_id) is None:
            raise KeyError("project not found")
        service = self.service_repository.get_service(service_id)
        if service is None or service.project_id != project_id:
            raise KeyError("service not found")
        if not service.build_enabled:
            raise ValueError("image build is not enabled")
        if not service.github_installation_id:
            raise ValueError("GitHub App installation is required")
        if not service.github_repository_id or not service.github_repository_full_name:
            raise ValueError("GitHub repository binding is required")
        return service

    def _issue_build_credential(
        self,
        build: ImageBuild,
        service: DockerService | None,
    ):
        if self.github_credentials is None:
            raise RuntimeError("GitHub App credential provider is not configured")
        installation_id = build.github_installation_id or (
            service.github_installation_id if service else 0
        )
        repository_id = build.github_repository_id or (
            service.github_repository_id if service else 0
        )
        repository_full_name = build.github_repository_full_name or (
            service.github_repository_full_name if service else ""
        )
        return self.github_credentials.issue_repository_credential(
            installation_id,
            repository_id,
            repository_full_name,
        )

    def _github_clone_url(self, service: DockerService) -> str:
        return f"https://github.com/{service.github_repository_full_name}.git"
