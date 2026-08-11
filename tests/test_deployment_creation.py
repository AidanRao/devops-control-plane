from __future__ import annotations

import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from contextlib import nullcontext

from app.infrastructure.github import (
    GitHubRepositoryBranch,
    GitHubRepositoryCommit,
)
from app.modules.deployment_creation.service import (
    DeploymentCreationConflict,
    DeploymentCreationService,
)
from app.modules.deployment_creation.router import create_deployment_request
from app.modules.deployment_creation.schemas import CreateDeploymentRequest
from app.modules.services.domain import (
    BranchTracking,
    DockerService,
    ServiceEnvironment,
)
from app.modules.services.service import ServiceService


def commit(sha: str = "a" * 40) -> GitHubRepositoryCommit:
    return GitHubRepositoryCommit(
        sha=sha,
        message="feat: create deployment",
        committed_at="2026-07-30T08:00:00Z",
        github_user={"login": "octocat", "avatar_url": "", "profile_url": ""},
        commit_author={"name": "Octocat", "email": "", "username": "octocat"},
    )


class FakeGitHub:
    def __init__(self):
        self.branches = {"main": "a" * 40, "release": "b" * 40}

    def get_repository_branch(self, _installation, _repository, _full_name, branch):
        from app.infrastructure.github import GitHubResourceNotFound

        if branch not in self.branches:
            raise GitHubResourceNotFound("GitHub branch or commit was not found")
        return GitHubRepositoryBranch(branch, self.branches[branch])

    def get_repository_commit(self, _installation, _repository, _full_name, sha):
        full_sha = self.branches.get(sha, sha)
        return commit(full_sha)


class DeploymentCreationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.service = DockerService(
            id="service-1",
            project_id="project-1",
            name="api",
            image_repository_id="image-repository-1",
            image_repository="registry.example/acme/api",
            build_enabled=True,
            build_agent_id="agent-1",
            github_installation_id=101,
            github_repository_id=202,
            github_repository_full_name="acme/api",
            github_repository_connected_at=datetime(
                2026, 7, 30, 7, 0, tzinfo=timezone.utc
            ),
        )
        self.environments = [
            ServiceEnvironment(
                id="environment-production",
                project_id="project-1",
                service_id="service-1",
                environment_name="production",
                agent_id="agent-1",
                container_base_name="api",
                container_name="project_production_api",
                branch_tracking=BranchTracking(
                    enabled=True, operator="is", branches=["main"]
                ),
            ),
            ServiceEnvironment(
                id="environment-preview",
                project_id="project-1",
                service_id="service-1",
                environment_name="preview",
                agent_id="agent-1",
                container_base_name="api",
                container_name="project_preview_api",
                branch_tracking=BranchTracking(
                    enabled=True, operator="in", branches=["main", "release"]
                ),
            ),
        ]
        self.manual_calls = []
        self.delivery_service = SimpleNamespace(
            repository=SimpleNamespace(list_recent_branches=lambda *_args, **_kwargs: []),
            create_manual_delivery=lambda **kwargs: self.manual_calls.append(kwargs)
            or SimpleNamespace(id="run-1", targets=[SimpleNamespace(id="target-1")]),
            create_image_delivery=lambda **kwargs: self.manual_calls.append(kwargs)
            or SimpleNamespace(id="run-image", targets=[SimpleNamespace(id="target-image")]),
        )
        self.github = FakeGitHub()
        self.creation = DeploymentCreationService(
            SimpleNamespace(get_service=lambda _id: self.service),
            SimpleNamespace(list_environments=lambda _id: self.environments),
            SimpleNamespace(
                list_tags=lambda _id: [],
                resolve_repository_full_name=lambda _id: "registry.example/acme/api",
            ),
            self.github,
            self.delivery_service,
            SimpleNamespace(start_deployment=lambda *_args: None),
        )

    async def test_branch_resolution_limits_multiple_matches(self):
        result = await self.creation.resolve("project-1", "service-1", "main")

        self.assertEqual(result["source"]["type"], "branch")
        self.assertEqual(
            result["environment"],
            {
                "mode": "choose",
                "selected": None,
                "candidates": ["production", "preview"],
            },
        )

    async def test_commit_resolution_offers_all_environments(self):
        result = await self.creation.resolve(
            "project-1", "service-1", "a" * 40
        )

        self.assertEqual(result["source"]["type"], "commit")
        self.assertIsNone(result["source"]["branch"])
        self.assertEqual(
            result["environment"]["candidates"], ["production", "preview"]
        )

    async def test_other_repository_url_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "different repository"):
            await self.creation.resolve(
                "project-1",
                "service-1",
                "https://github.com/other/api/tree/main",
            )

    async def test_branch_movement_requires_resolving_again(self):
        with self.assertRaisesRegex(DeploymentCreationConflict, "branch changed"):
            await self.creation.create_git(
                "project-1",
                "service-1",
                reference_type="branch",
                branch="main",
                commit_sha="b" * 40,
                environment_name="production",
            )

    async def test_manual_delivery_uses_resolved_commit_and_selected_environment(self):
        await self.creation.create_git(
            "project-1",
            "service-1",
            reference_type="branch",
            branch="release",
            commit_sha="b" * 40,
            environment_name="preview",
        )

        self.assertEqual(self.manual_calls[0]["source_type"], "branch")
        self.assertEqual(self.manual_calls[0]["commit_sha"], "b" * 40)
        self.assertEqual(self.manual_calls[0]["environment_name"], "preview")

    def test_options_fall_back_to_explicit_environment_branches(self):
        result = self.creation.options("project-1", "service-1")

        self.assertEqual(result["git"]["suggested_branches"], ["main", "release"])
        self.assertEqual(result["image"]["repository"], "registry.example/acme/api")

    def test_image_creation_is_delegated_to_delivery(self):
        run = self.creation.create_image(
            "project-1",
            "service-1",
            image_tag="release-42",
            environment_name="production",
        )

        self.assertEqual(run.id, "run-image")
        self.assertEqual(
            self.manual_calls[-1],
            {
                "project_id": "project-1",
                "service_id": "service-1",
                "image_tag": "release-42",
                "environment_name": "production",
            },
        )

    def test_repository_connected_at_changes_only_with_binding_identity(self):
        service = self.service
        original = service.github_repository_connected_at
        identity = ServiceService._github_repository_identity(service)

        ServiceService._sync_github_repository_connected_at(service, identity)
        self.assertEqual(service.github_repository_connected_at, original)

        service.github_repository_id = 303
        ServiceService._sync_github_repository_connected_at(service, identity)
        self.assertNotEqual(service.github_repository_connected_at, original)

        service.github_repository_id = 0
        service.github_repository_full_name = ""
        ServiceService._sync_github_repository_connected_at(
            service, ServiceService._github_repository_identity(service)
        )
        self.assertIsNone(service.github_repository_connected_at)

    async def test_image_request_submits_delivery_task_and_returns_target(self):
        submitted = []
        dependencies = SimpleNamespace(
            service=SimpleNamespace(
                create_image=lambda *_args, **_kwargs: SimpleNamespace(
                    id="run-image",
                    targets=[SimpleNamespace(id="target-image")],
                )
            ),
            workflow_launcher=SimpleNamespace(
                unit_of_work=lambda: nullcontext(),
                start=lambda **kwargs: submitted.append(kwargs)
                or SimpleNamespace(id="workflow-image")
            ),
        )

        response = await create_deployment_request(
            "project-1",
            "service-1",
            CreateDeploymentRequest(
                source={"type": "image", "image_tag": "release-42"},
                environment_name="production",
            ),
            dependencies,
            SimpleNamespace(id="internal-user-1"),
        )

        self.assertEqual(response.model_dump(), {"id": "target-image", "workflowRunId": "workflow-image"})
        self.assertEqual(submitted[0]["workflow_type"], "delivery")
        self.assertEqual(submitted[0]["resource_type"], "delivery-run")
        self.assertEqual(submitted[0]["resource_id"], "run-image")
        self.assertEqual(submitted[0]["requested_by"], "internal-user-1")
