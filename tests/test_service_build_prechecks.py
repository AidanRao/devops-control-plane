from __future__ import annotations

import unittest
from unittest.mock import patch

from fastapi import BackgroundTasks
from pydantic import ValidationError

from app.modules.agents.domain import CommandExecutionResult
from app.modules.image_builds.prechecks import (
    BuildPrecheckInput,
    BuildPrecheckService,
    BuildPrecheckTask,
    InMemoryBuildPrecheckStore,
)
from app.modules.image_builds.schemas import BuildPrecheckRequest
from app.modules.services.schemas import ServicePayload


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
