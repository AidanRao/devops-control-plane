from __future__ import annotations

import unittest
from unittest.mock import patch

from fastapi import BackgroundTasks
from pydantic import ValidationError

from app.api import routes
from app.deployments.domain import CommandExecutionResult
from app.deployments.prechecks import (
    BuildPrecheckInput,
    BuildPrecheckService,
    BuildPrecheckTask,
    InMemoryBuildPrecheckStore,
)
from app.schemas.rest import BuildPrecheckRequest, ServicePayload


class FakeExecutor:
    def __init__(self, results):
        self.results = list(results)
        self.commands = []

    async def execute(self, agent_id, command, timeout_seconds=30):
        self.commands.append(command)
        return self.results.pop(0)


class FakePrecheckService:
    def __init__(self):
        self.tasks = {}

    def start(self, request):
        task = BuildPrecheckTask(id="precheck-1", input=request)
        self.tasks[task.id] = task
        return task

    async def run(self, task_id):
        return self.tasks[task_id]

    def get(self, task_id):
        return self.tasks.get(task_id)


class BuildPrecheckServiceTests(unittest.IsolatedAsyncioTestCase):
    def request(self, **overrides):
        values = dict(
            agent_id="agent-1",
            git_repository="git@example.com:billing/api.git",
            git_ref="main",
            dockerfile_path="Dockerfile",
            build_context_dir=".",
            multi_platform_enabled=False,
            platforms=[],
        )
        values.update(overrides)
        return BuildPrecheckInput(**values)

    async def test_runs_all_checks_in_fixed_order(self):
        executor = FakeExecutor([
            CommandExecutionResult(0, "Docker version", ""),
            CommandExecutionResult(0, "github.com/docker/buildx", ""),
            CommandExecutionResult(0, "abc refs/heads/main", ""),
            CommandExecutionResult(0, "abc refs/heads/main", ""),
            CommandExecutionResult(0, "", ""),
            CommandExecutionResult(0, "", ""),
            CommandExecutionResult(0, "", ""),
            CommandExecutionResult(0, "", ""),
            CommandExecutionResult(0, "", ""),  # cleanup
        ])
        service = BuildPrecheckService(
            InMemoryBuildPrecheckStore(),
            executor,
            agent_exists=lambda value: value == "agent-1",
            agent_online=lambda value: value == "agent-1",
        )

        task = service.start(self.request())
        task = await service.run(task.id)

        self.assertEqual(task.status, "Succeeded")
        self.assertEqual(
            [item.key for group in task.groups for item in group.items],
            [
                "agent_online", "docker_available", "buildx_available",
                "git_accessible", "git_ref_exists", "git_checkout",
                "dockerfile_exists", "context_directory_exists",
                "dockerfile_context_compatible",
            ],
        )

    async def test_stops_after_failure_and_skips_remaining_items(self):
        executor = FakeExecutor([
            CommandExecutionResult(1, "", "Cannot connect to Docker daemon"),
        ])
        service = BuildPrecheckService(
            InMemoryBuildPrecheckStore(),
            executor,
            agent_exists=lambda value: True,
            agent_online=lambda value: True,
        )

        task = service.start(self.request())
        task = await service.run(task.id)

        statuses = [item.status for group in task.groups for item in group.items]
        self.assertEqual(statuses[0], "Succeeded")
        self.assertEqual(statuses[1], "Failed")
        self.assertEqual(statuses[2:], ["Skipped"] * 7)
        self.assertEqual(len(executor.commands), 1)

    async def test_offline_agent_dispatches_no_commands(self):
        executor = FakeExecutor([])
        service = BuildPrecheckService(
            InMemoryBuildPrecheckStore(),
            executor,
            agent_exists=lambda value: True,
            agent_online=lambda value: False,
        )

        task = await service.run(service.start(self.request()).id)

        self.assertEqual(task.groups[0].items[0].status, "Failed")
        self.assertEqual(executor.commands, [])

    async def test_reports_running_and_completed_item_progress(self):
        executor = FakeExecutor([])
        service = BuildPrecheckService(
            InMemoryBuildPrecheckStore(),
            executor,
            agent_exists=lambda value: True,
            agent_online=lambda value: False,
        )
        snapshots = []

        await service.run(
            service.start(BuildPrecheckInput(
                agent_id="agent-1",
                github_installation_id=101,
                github_repository_id=202,
                github_repository_full_name="billing/api",
                git_ref="main",
                dockerfile_path="Dockerfile",
                build_context_dir=".",
            )).id,
            lambda task: snapshots.append([
                item.status for group in task.groups for item in group.items
            ]),
        )

        self.assertGreaterEqual(len(snapshots), 3)
        self.assertEqual(snapshots[0], ["Pending"] * 9)
        self.assertEqual(snapshots[1][0], "Running")
        self.assertEqual(snapshots[-1][0], "Failed")
        self.assertEqual(snapshots[-1][1:], ["Skipped"] * 8)

    async def test_rejects_repository_escape_paths(self):
        service = BuildPrecheckService(
            InMemoryBuildPrecheckStore(),
            FakeExecutor([]),
            agent_exists=lambda value: True,
            agent_online=lambda value: True,
        )

        with self.assertRaisesRegex(ValueError, "inside the repository"):
            service.start(self.request(dockerfile_path="../Dockerfile"))

    async def test_rejects_unsupported_multi_platform_values(self):
        service = BuildPrecheckService(
            InMemoryBuildPrecheckStore(),
            FakeExecutor([]),
            agent_exists=lambda value: True,
            agent_online=lambda value: True,
        )

        with self.assertRaisesRegex(ValueError, "unsupported build platform"):
            service.start(self.request(
                multi_platform_enabled=True,
                platforms=["linux/riscv64"],
            ))

    async def test_queries_exact_ref_and_cleans_workspace(self):
        executor = FakeExecutor([
            CommandExecutionResult(0, "Docker version", ""),
            CommandExecutionResult(0, "github.com/docker/buildx", ""),
            CommandExecutionResult(0, "abc refs/heads/main", ""),
            CommandExecutionResult(0, "abc refs/heads/main", ""),
            CommandExecutionResult(0, "", ""),
            CommandExecutionResult(0, "", ""),
            CommandExecutionResult(0, "", ""),
            CommandExecutionResult(0, "", ""),
            CommandExecutionResult(0, "", ""),
        ])
        service = BuildPrecheckService(
            InMemoryBuildPrecheckStore(),
            executor,
            agent_exists=lambda value: True,
            agent_online=lambda value: True,
        )

        await service.run(service.start(self.request()).id)

        self.assertIn("refs/heads/main", executor.commands[3])
        self.assertIn("refs/tags/main", executor.commands[3])
        self.assertTrue(executor.commands[-1].startswith("rm -rf "))

    async def test_failure_message_is_limited(self):
        executor = FakeExecutor([
            CommandExecutionResult(1, "", "x" * 5000),
        ])
        service = BuildPrecheckService(
            InMemoryBuildPrecheckStore(),
            executor,
            agent_exists=lambda value: True,
            agent_online=lambda value: True,
        )

        task = await service.run(service.start(self.request()).id)

        self.assertLessEqual(len(task.groups[0].items[1].message), 4096)

    async def test_start_and_get_precheck_endpoints(self):
        fake = FakePrecheckService()
        body = BuildPrecheckRequest(
            agent_id="agent-1",
            git_repository="git@example.com:billing/api.git",
            git_ref="main",
            dockerfile_path="Dockerfile",
            build_context_dir=".",
            multi_platform_enabled=True,
            platforms=["linux/amd64"],
        )
        background = BackgroundTasks()

        with patch.object(routes, "build_precheck_service", fake):
            created = await routes.create_service_build_precheck_endpoint(
                body, background
            )
            fetched = await routes.get_service_build_precheck_endpoint(created.id)

        self.assertEqual(created.status, "Pending")
        self.assertEqual(fetched.groups[0].items[0].key, "agent_online")
        self.assertEqual(len(background.tasks), 1)

    def test_rest_schemas_validate_build_settings(self):
        base = dict(
            name="api",
            default_agent_id="agent-1",
            container_name="billing-api",
            image_repository_id="repository-1",
        )

        with self.assertRaises(ValidationError):
            ServicePayload(**base, build_timeout_minutes=0)
        with self.assertRaises(ValidationError):
            ServicePayload(**base, build_timeout_minutes=61)
        with self.assertRaises(ValidationError):
            BuildPrecheckRequest(
                agent_id="agent-1",
                git_repository="git@example.com:billing/api.git",
                git_ref="main",
                dockerfile_path="Dockerfile",
                build_context_dir=".",
                multi_platform_enabled=True,
                platforms=[],
            )
        with self.assertRaises(ValidationError):
            BuildPrecheckRequest(
                agent_id="agent-1",
                git_repository="git@example.com:billing/api.git",
                git_ref="main",
                dockerfile_path="Dockerfile",
                build_context_dir=".",
                multi_platform_enabled=True,
                platforms=["linux/riscv64"],
            )
