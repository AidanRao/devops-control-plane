from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import unquote, urlsplit

from ...infrastructure.github import (
    GitHubAppClient,
    GitHubRepositoryCommit,
    GitHubResourceNotFound,
)
from ..deliveries.service import DeliveryService
from ..deployments.service import DeploymentService
from ..image_registries.service import ImageRegistryService
from ..services.domain import DockerService, ServiceEnvironment
from ..services.repository import ServiceEnvironmentRepository, ServiceRepository


COMMIT_PATTERN = re.compile(r"^[0-9a-fA-F]{7,40}$")


class DeploymentCreationConflict(RuntimeError):
    pass


@dataclass(frozen=True)
class ParsedGitReference:
    kind: str
    value: str


@dataclass(frozen=True)
class ResolvedGitReference:
    source_type: str
    branch: str
    commit: GitHubRepositoryCommit


class DeploymentCreationService:
    def __init__(
        self,
        service_repository: ServiceRepository,
        environment_repository: ServiceEnvironmentRepository,
        image_registry_service: ImageRegistryService,
        github_client: GitHubAppClient,
        delivery_service: DeliveryService,
        deployment_service: DeploymentService,
    ) -> None:
        self.service_repository = service_repository
        self.environment_repository = environment_repository
        self.image_registry_service = image_registry_service
        self.github_client = github_client
        self.delivery_service = delivery_service
        self.deployment_service = deployment_service

    def options(self, project_id: str, service_id: str) -> dict:
        service = self._require_service(project_id, service_id)
        environments = self.environment_repository.list_environments(service.id)
        recent_branches = self.delivery_service.repository.list_recent_branches(
            service.id,
            limit=3,
        )
        if len(recent_branches) < 3:
            for environment in environments:
                tracking = environment.branch_tracking
                if not tracking.enabled or tracking.operator not in {"is", "in"}:
                    continue
                for branch in tracking.branches:
                    if branch and branch not in recent_branches:
                        recent_branches.append(branch)
                    if len(recent_branches) == 3:
                        break
                if len(recent_branches) == 3:
                    break

        tags = sorted(
            self.image_registry_service.list_tags(service.image_repository_id),
            key=self._tag_timestamp,
            reverse=True,
        )
        repository_url = (
            f"https://github.com/{service.github_repository_full_name}"
            if service.github_repository_full_name
            else ""
        )
        return {
            "git": {
                "enabled": bool(
                    service.build_enabled
                    and service.github_installation_id
                    and service.github_repository_id
                    and service.github_repository_full_name
                ),
                "repository_full_name": service.github_repository_full_name,
                "repository_url": repository_url,
                "connected_at": service.github_repository_connected_at,
                "suggested_branches": recent_branches,
            },
            "image": {
                "repository_id": service.image_repository_id,
                "repository": service.image_repository
                or self.image_registry_service.resolve_repository_full_name(
                    service.image_repository_id
                ),
                "tags": [
                    {
                        "tag": tag.tag,
                        "created_at": self._tag_created_at(tag),
                    }
                    for tag in tags
                ],
            },
            "environments": [
                environment.environment_name for environment in environments
            ],
        }

    async def resolve(
        self,
        project_id: str,
        service_id: str,
        reference: str,
    ) -> dict:
        service = self._require_git_service(project_id, service_id)
        parsed = self._parse_reference(reference, service.github_repository_full_name)
        resolved = await self._resolve_reference(service, parsed)
        environments = self.environment_repository.list_environments(service.id)
        environment_resolution = self._environment_resolution(
            environments,
            resolved.branch if resolved.source_type == "branch" else "",
        )
        return {
            "source": {
                "type": resolved.source_type,
                "branch": resolved.branch or None,
                "commit_sha": resolved.commit.sha,
                "short_commit": resolved.commit.sha[:7],
                "message": resolved.commit.message,
                "committed_at": resolved.commit.committed_at or None,
            },
            "environment": environment_resolution,
        }

    async def create_git(
        self,
        project_id: str,
        service_id: str,
        *,
        reference_type: str,
        branch: str,
        commit_sha: str,
        environment_name: str,
    ):
        service = self._require_git_service(project_id, service_id)
        if reference_type == "branch":
            clean_branch = str(branch or "").strip()
            if not clean_branch:
                raise ValueError("branch is required")
            resolved = await self._resolve_branch(service, clean_branch)
            if resolved.commit.sha != commit_sha:
                raise DeploymentCreationConflict(
                    "The branch changed after it was resolved. Resolve it again."
                )
        elif reference_type == "commit":
            resolved = await self._resolve_commit(service, commit_sha)
            if resolved.commit.sha != commit_sha:
                raise DeploymentCreationConflict(
                    "The commit changed after it was resolved. Resolve it again."
                )
        else:
            raise ValueError("unsupported Git source type")

        environments = self.environment_repository.list_environments(service.id)
        environment_resolution = self._environment_resolution(
            environments,
            resolved.branch if resolved.source_type == "branch" else "",
        )
        candidates = environment_resolution["candidates"]
        if environment_name not in candidates:
            raise DeploymentCreationConflict(
                "The available deployment environments changed. Resolve the source again."
            )
        return self.delivery_service.create_manual_delivery(
            project_id=project_id,
            service_id=service_id,
            source_type=resolved.source_type,
            git_branch=resolved.branch,
            commit_sha=resolved.commit.sha,
            commit_message=resolved.commit.message,
            committed_at=resolved.commit.committed_at,
            github_metadata={
                "github_user": resolved.commit.github_user,
                "commit_author": resolved.commit.commit_author,
            },
            environment_name=environment_name,
        )

    def create_image(
        self,
        project_id: str,
        service_id: str,
        *,
        image_tag: str,
        environment_name: str,
    ):
        return self.delivery_service.create_image_delivery(
            project_id=project_id,
            service_id=service_id,
            image_tag=image_tag,
            environment_name=environment_name,
        )

    async def _resolve_reference(
        self,
        service: DockerService,
        parsed: ParsedGitReference,
    ) -> ResolvedGitReference:
        if parsed.kind == "branch":
            return await self._resolve_branch(service, parsed.value)
        if parsed.kind == "commit":
            return await self._resolve_commit(service, parsed.value)
        try:
            return await self._resolve_branch(service, parsed.value)
        except GitHubResourceNotFound:
            return await self._resolve_commit(service, parsed.value)

    async def _resolve_branch(
        self,
        service: DockerService,
        branch: str,
    ) -> ResolvedGitReference:
        branch_result = await asyncio.to_thread(
            self.github_client.get_repository_branch,
            service.github_installation_id,
            service.github_repository_id,
            service.github_repository_full_name,
            branch,
        )
        commit = await asyncio.to_thread(
            self.github_client.get_repository_commit,
            service.github_installation_id,
            service.github_repository_id,
            service.github_repository_full_name,
            branch_result.commit_sha,
        )
        return ResolvedGitReference("branch", branch_result.name, commit)

    async def _resolve_commit(
        self,
        service: DockerService,
        commit_sha: str,
    ) -> ResolvedGitReference:
        commit = await asyncio.to_thread(
            self.github_client.get_repository_commit,
            service.github_installation_id,
            service.github_repository_id,
            service.github_repository_full_name,
            commit_sha,
        )
        return ResolvedGitReference("commit", "", commit)

    @staticmethod
    def _parse_reference(
        reference: str,
        repository_full_name: str,
    ) -> ParsedGitReference:
        clean_reference = str(reference or "").strip()
        if not clean_reference:
            raise ValueError("Branch, commit, or URL is required")
        if clean_reference.startswith(("http://", "https://")):
            parsed = urlsplit(clean_reference)
            if parsed.scheme != "https" or parsed.netloc.casefold() != "github.com":
                raise ValueError("Only HTTPS GitHub URLs are supported")
            parts = [unquote(part) for part in parsed.path.strip("/").split("/") if part]
            if len(parts) < 2:
                raise ValueError("The GitHub URL does not contain a repository")
            linked_repository = f"{parts[0]}/{parts[1].removesuffix('.git')}"
            if linked_repository.casefold() != repository_full_name.casefold():
                raise ValueError(
                    "The provided link points to a different repository than the one connected to this service."
                )
            if len(parts) < 4 or parts[2] not in {"tree", "commit"}:
                raise ValueError("The GitHub URL must point to a branch or commit")
            value = "/".join(parts[3:]).strip()
            if not value:
                raise ValueError("The GitHub URL does not contain a branch or commit")
            if parts[2] == "commit":
                if not COMMIT_PATTERN.fullmatch(value):
                    raise ValueError("The GitHub commit URL is invalid")
                return ParsedGitReference("commit", value)
            return ParsedGitReference("branch", value)
        if any(character.isspace() for character in clean_reference):
            raise ValueError("Branch names and commit SHAs must not contain whitespace")
        if COMMIT_PATTERN.fullmatch(clean_reference):
            return ParsedGitReference("ambiguous", clean_reference)
        return ParsedGitReference("branch", clean_reference)

    @staticmethod
    def _environment_resolution(
        environments: list[ServiceEnvironment],
        branch: str,
    ) -> dict:
        all_names = [environment.environment_name for environment in environments]
        if not branch:
            return {"mode": "choose", "selected": None, "candidates": all_names}
        matched = [
            environment.environment_name
            for environment in environments
            if environment.branch_tracking.matches(branch)
        ]
        if len(matched) == 1:
            return {
                "mode": "resolved",
                "selected": matched[0],
                "candidates": matched,
            }
        return {
            "mode": "choose",
            "selected": None,
            "candidates": matched or all_names,
        }

    def _require_service(self, project_id: str, service_id: str) -> DockerService:
        service = self.service_repository.get_service(service_id)
        if service is None or service.project_id != project_id:
            raise KeyError("service not found")
        return service

    def _require_git_service(self, project_id: str, service_id: str) -> DockerService:
        service = self._require_service(project_id, service_id)
        if not service.build_enabled:
            raise ValueError("Git repository deployments are not enabled")
        if (
            not service.github_installation_id
            or not service.github_repository_id
            or not service.github_repository_full_name
        ):
            raise ValueError("GitHub repository binding is required")
        return service

    @staticmethod
    def _tag_created_at(tag) -> datetime | None:
        values = [
            platform.created_at
            for platform in tag.platforms
            if platform.created_at is not None
        ]
        return max(values) if values else None

    @staticmethod
    def _tag_timestamp(tag) -> float:
        value = DeploymentCreationService._tag_created_at(tag)
        return value.timestamp() if value is not None else 0
