from __future__ import annotations

import time
import uuid
from typing import Any, Mapping

from ..agents.commands import AgentCommandStore
from ..agents.schemas import CommandPushPayload, RuntimeOperationPushPayload
from .domain import NodeExecutionContext, WaitExternal


class AgentActivityLauncher:
    """Starts one durable external operation and immediately yields the worker."""

    def __init__(self, command_store: AgentCommandStore) -> None:
        self.command_store = command_store

    @staticmethod
    def execution_id(context: NodeExecutionContext) -> str:
        return str(
            uuid.uuid5(
                uuid.NAMESPACE_URL,
                f"devops-control-plane:workflow-activity:{context.attempt_id}",
            )
        )

    def start_shell(
        self,
        context: NodeExecutionContext,
        *,
        agent_id: str,
        command: str,
        display_command: str,
        timeout_seconds: int,
        output_projection: Mapping[str, str] | None = None,
    ) -> WaitExternal:
        execution_id = self.execution_id(context)
        payload = CommandPushPayload(
            task_uuid=execution_id,
            command=command,
            correlationId=execution_id,
            timeoutSeconds=timeout_seconds,
        ).model_dump()
        stream_id = self.command_store.enqueue(
            command_id=execution_id,
            agent_id=agent_id,
            operation="shell.command",
            event="command.push",
            payload=payload,
            persisted_payload={
                "task_uuid": execution_id,
                "correlationId": execution_id,
                "timeoutSeconds": timeout_seconds,
                "displayCommand": display_command,
                **(
                    {"outputProjection": dict(output_projection)}
                    if output_projection
                    else {}
                ),
            },
            encrypt_payload=True,
            timeout_seconds=timeout_seconds,
            workflow_node_attempt_id=context.attempt_id,
        )
        return WaitExternal(execution_id, stream_id)

    def start_runtime(
        self,
        context: NodeExecutionContext,
        *,
        agent_id: str,
        deployment_id: str,
        operation_type: str,
        spec: Mapping[str, Any],
        persisted_spec: Mapping[str, Any] | None = None,
        timeout_seconds: int,
    ) -> WaitExternal:
        execution_id = self.execution_id(context)
        payload = RuntimeOperationPushPayload(
            protocolVersion=1,
            operationId=execution_id,
            deploymentId=deployment_id,
            stepId=context.node_run_id,
            stepName=context.node_key,
            runtime="docker",
            type=operation_type,
            timeoutSeconds=timeout_seconds,
            spec=dict(spec),
            requestedAt=int(time.time() * 1000),
        ).model_dump()
        stream_id = self.command_store.enqueue(
            command_id=execution_id,
            agent_id=agent_id,
            operation=operation_type,
            event="runtime.operation.push",
            payload=payload,
            persisted_payload={**payload, "spec": dict(persisted_spec or spec)},
            encrypt_payload=True,
            timeout_seconds=timeout_seconds,
            workflow_node_attempt_id=context.attempt_id,
        )
        return WaitExternal(execution_id, stream_id)
