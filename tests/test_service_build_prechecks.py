from __future__ import annotations

import unittest
from types import SimpleNamespace

from pydantic import ValidationError

from app.modules.image_builds.prechecks import (
    PRECHECK_ITEM_KEYS,
    BuildPrecheckCommandFactory,
    BuildPrecheckInput,
)
from app.modules.image_builds.router import (
    _build_precheck_groups,
    get_service_build_precheck_endpoint,
)
from app.modules.image_builds.schemas import BuildPrecheckRequest
from app.modules.image_builds.workflow import (
    BuildPrecheckWorkflowDefinition,
    BuildPrecheckWorkflowHandler,
)
from app.modules.services.schemas import BuildConfigPayload
from app.modules.workflows.domain import (
    NodeExecutionContext,
    NodeStatus,
    WaitExternal,
    WorkflowStatus,
)


class FakeActivities:
    def __init__(self):
        self.calls = []

    def start_shell(self, context, **kwargs):
        self.calls.append((context, kwargs))
        return WaitExternal("command-1", "stream-1")


class FakeCredentials:
    def issue_repository_credential(self, *_args):
        return SimpleNamespace(
            clone_url="https://github.com/billing/api.git",
            token="secret-token",
        )


class BuildPrecheckWorkflowTests(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def request() -> BuildPrecheckInput:
        return BuildPrecheckInput(
            agent_id="agent-1",
            github_installation_id=101,
            github_repository_id=202,
            github_repository_full_name="billing/api",
            git_ref="main",
            dockerfile_path="Dockerfile",
            build_context_dir=".",
        )

    async def test_each_visible_check_is_a_durable_nonblocking_workflow_node(self):
        definition = BuildPrecheckWorkflowDefinition()
        self.assertEqual(definition.version, 1)
        graph = definition.build_graph(vars(self.request()))
        self.assertEqual(
            [node.key for node in graph.nodes],
            ["validate_input", *PRECHECK_ITEM_KEYS],
        )

        activities = FakeActivities()
        handler = BuildPrecheckWorkflowHandler(
            activities,
            agent_exists=lambda _value: True,
            agent_online=lambda _value: True,
            github_credentials=FakeCredentials(),
        )
        context = NodeExecutionContext(
            workflow_run_id="workflow-1",
            node_run_id="node-1",
            attempt_id="attempt-1",
            node_key="docker_available",
            workflow_input=vars(self.request()),
            node_input={},
            dependency_outputs={},
        )

        decision = await handler.execute(context)

        self.assertIsInstance(decision, WaitExternal)
        self.assertEqual(activities.calls[0][1]["agent_id"], "agent-1")
        self.assertEqual(activities.calls[0][1]["command"], "docker version")

    def test_api_projection_exposes_current_item_and_skips_blocked_tail(self):
        nodes = [
            SimpleNamespace(
                node_key="agent_online",
                status=NodeStatus.SUCCEEDED,
                error_message=None,
            ),
            SimpleNamespace(
                node_key="docker_available",
                status=NodeStatus.WAITING_EXTERNAL,
                error_message=None,
            ),
        ]
        groups = _build_precheck_groups(nodes, WorkflowStatus.RUNNING)
        self.assertEqual(groups[0]["items"][0]["status"], "Succeeded")
        self.assertEqual(groups[0]["items"][1]["status"], "Running")

        nodes[1].status = NodeStatus.FAILED
        nodes[1].error_message = "Docker is unavailable"
        groups = _build_precheck_groups(nodes, WorkflowStatus.FAILED)
        statuses = [
            item["status"] for group in groups for item in group["items"]
        ]
        self.assertEqual(statuses[:2], ["Succeeded", "Failed"])
        self.assertEqual(statuses[2:], ["Skipped"] * 7)
        self.assertEqual(groups[0]["items"][1]["message"], "Docker is unavailable")

    def test_final_dockerfile_check_always_cleans_its_workspace(self):
        command, _display, _timeout = BuildPrecheckCommandFactory().command(
            "dockerfile_context_compatible",
            self.request(),
            "workflow-1",
        )
        self.assertIn("trap 'rm -rf $HOME/.devops-control-plane/prechecks/workflow-1' EXIT", command)

    def test_succeeded_workflow_returns_a_valid_terminal_view(self):
        request = self.request()
        workflow = SimpleNamespace(
            id="workflow-1",
            type="build-precheck",
            status=WorkflowStatus.SUCCEEDED,
            input=vars(request),
        )
        nodes = [
            SimpleNamespace(
                node_key=key,
                status=NodeStatus.SUCCEEDED,
                error_message=None,
            )
            for key in PRECHECK_ITEM_KEYS
        ]

        class Repository:
            def get(self, _workflow_run_id):
                return workflow

            def list_nodes(self, _workflow_run_id):
                return nodes

        view = get_service_build_precheck_endpoint(
            "project-1",
            workflow.id,
            SimpleNamespace(workflow_repository=Repository()),
        )

        self.assertEqual(view.status, "Succeeded")
        self.assertEqual(
            [item.status for group in view.groups for item in group.items],
            ["Succeeded"] * 9,
        )

    def test_rest_schemas_validate_build_settings(self):
        with self.assertRaises(ValidationError):
            BuildConfigPayload(timeout_minutes=0)
        with self.assertRaises(ValidationError):
            BuildConfigPayload(timeout_minutes=61)
        with self.assertRaises(ValidationError):
            BuildConfigPayload(default_git_branch="main")
        with self.assertRaises(ValidationError):
            BuildPrecheckRequest(
                agent_id="agent-1",
                github_installation_id=101,
                github_repository_id=202,
                github_repository_full_name="billing/api",
                git_ref="main",
                dockerfile_path="Dockerfile",
                build_context_dir=".",
                multi_platform_enabled=True,
                platforms=[],
            )
        with self.assertRaises(ValidationError):
            BuildPrecheckRequest(
                agent_id="agent-1",
                github_installation_id=101,
                github_repository_id=202,
                github_repository_full_name="billing/api",
                git_ref="main",
                dockerfile_path="Dockerfile",
                build_context_dir=".",
                multi_platform_enabled=True,
                platforms=["linux/riscv64"],
            )
