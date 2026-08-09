from __future__ import annotations

from typing import Mapping

from ..workflows.domain import (
    ActivityNode,
    CompleteNode,
    FailNode,
    FailureCategory,
    NodeExecutionContext,
    RetryPolicy,
    SkipNode,
    WorkflowFailure,
    WorkflowGraph,
    WorkflowOutcome,
)
from ..workflows.activities import AgentActivityLauncher
from .activities import DeploymentOperationFactory
from .service import DeploymentService


class DeployWorkflowDefinition:
    type = "deployment"
    version = 1

    def build_graph(self, workflow_input: Mapping[str, object]) -> WorkflowGraph:
        dependencies = {
            "validate_target": (),
            "pull_image": ("validate_target",),
            "ensure_networks": ("pull_image",),
            "inspect_existing_container": ("ensure_networks",),
            "stop_existing_container": ("inspect_existing_container",),
            "remove_existing_container": (
                "inspect_existing_container",
                "stop_existing_container",
            ),
            "start_container": ("remove_existing_container",),
            "connect_networks": ("start_container",),
            "verify_running": ("connect_networks",),
            "health_check": ("verify_running",),
            "complete": ("health_check",),
        }
        return WorkflowGraph(
            tuple(
                ActivityNode(
                    key=key,
                    handler="deployment.step",
                    dependencies=dependencies[key],
                    retry_policy=RetryPolicy(max_attempts=3),
                )
                for key in dependencies
            )
        )

    def aggregate(self, workflow_input, node_outputs) -> WorkflowOutcome:
        deployment_id = str(workflow_input["deployment_id"])
        return WorkflowOutcome(
            code="DEPLOYMENT_SUCCEEDED",
            output=dict(node_outputs.get("complete") or {}),
            resource_refs={"deployment": deployment_id},
        )


class DeployWorkflowHandler:
    def __init__(
        self,
        service: DeploymentService,
        activities: AgentActivityLauncher,
        operations: DeploymentOperationFactory | None = None,
    ) -> None:
        self.service = service
        self.activities = activities
        self.operations = operations or DeploymentOperationFactory()

    async def execute(self, context: NodeExecutionContext):
        deployment_id = str(context.workflow_input.get("deployment_id") or "")
        deployment = self.service.get_deployment(deployment_id)
        if deployment is None:
            raise ValueError("deployment not found")
        service, environment, registry_auth = self.service.execution_configuration(
            deployment
        )
        if context.node_key == "validate_target":
            if environment.agent_id != deployment.target_agent_id:
                raise ValueError("deployment target does not match configuration snapshot")
            return CompleteNode(
                {"deployment_id": deployment.id, "agent_id": deployment.target_agent_id}
            )
        if context.node_key == "pull_image":
            return self._start_runtime(
                context, deployment, self.operations.image_pull(deployment, registry_auth)
            )
        if context.node_key == "ensure_networks":
            command = self.operations.ensure_networks(environment)
            return SkipNode({"reason": "no Docker networks configured"}) if command is None else self._start_shell(context, deployment, command)
        if context.node_key == "inspect_existing_container":
            return self._start_runtime(
                context, deployment, self.operations.inspect(deployment)
            )
        if context.node_key in {"stop_existing_container", "remove_existing_container"}:
            inspect = context.dependency_outputs.get("inspect_existing_container") or {}
            if not bool((inspect.get("details") or {}).get("exists")):
                return SkipNode({"reason": "container does not exist"})
            operation = (
                self.operations.stop(deployment)
                if context.node_key == "stop_existing_container"
                else self.operations.remove(deployment)
            )
            return self._start_runtime(context, deployment, operation)
        if context.node_key == "start_container":
            return self._start_runtime(
                context, deployment, self.operations.run(deployment, environment)
            )
        if context.node_key == "connect_networks":
            command = self.operations.connect_networks(deployment, environment)
            return SkipNode({"reason": "no additional Docker networks configured"}) if command is None else self._start_shell(context, deployment, command)
        if context.node_key == "verify_running":
            return self._start_runtime(
                context, deployment, self.operations.verify_running(deployment)
            )
        if context.node_key == "health_check":
            operation = self.operations.health_check(deployment, service)
            return SkipNode({"reason": "health check is disabled"}) if operation is None else self._start_runtime(context, deployment, operation)
        if context.node_key == "complete":
            return CompleteNode(
                {
                    "deployment_id": deployment.id,
                    "environment": deployment.environment_name,
                    "container_name": deployment.container_name,
                    "image": self.operations.runtime_image_reference(deployment),
                }
            )
        return CompleteNode({})

    def _start_runtime(self, context, deployment, operation):
        operation_type, spec, persisted_spec, timeout = operation
        return self.activities.start_runtime(
            context,
            agent_id=deployment.target_agent_id,
            deployment_id=deployment.id,
            operation_type=operation_type,
            spec=spec,
            persisted_spec=persisted_spec,
            timeout_seconds=max(1, int(timeout)),
        )

    def _start_shell(self, context, deployment, command):
        raw, display, timeout = command
        return self.activities.start_shell(
            context,
            agent_id=deployment.target_agent_id,
            command=raw,
            display_command=display,
            timeout_seconds=max(1, int(timeout)),
        )
