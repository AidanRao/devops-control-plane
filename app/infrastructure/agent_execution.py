from __future__ import annotations

import asyncio
import base64
import logging
import shlex
import uuid
from types import SimpleNamespace
from typing import Callable, Mapping, Protocol

logger = logging.getLogger(__name__)

from ..modules.agents.domain import CommandExecutionResult
from ..modules.agents.schemas import CreateCommandRequest
from ..modules.agents.schemas import CommandPushPayload
from ..shared.execution_context import current_workflow_node_attempt_id

class CommandExecutor(Protocol):
    async def execute(
        self,
        agent_id: str,
        command: str,
        timeout_seconds: int = 30,
        display_command: str | None = None,
        on_started: Callable[[str], None] | None = None,
    ) -> CommandExecutionResult:
        ...


class RuntimeOperationExecutor(Protocol):
    async def execute(
        self,
        *,
        agent_id: str,
        operation_id: str,
        deployment_id: str,
        step_id: str,
        step_name: str,
        operation_type: str,
        spec: dict,
        timeout_seconds: int,
    ):
        ...

    async def ack(self, result) -> None:
        ...


class DurableAgentCommandExecutor:
    supports_display_commands = True
    supports_command_tracking = True

    def __init__(self, command_store) -> None:
        self.command_store = command_store

    async def execute(
        self,
        agent_id: str,
        command: str,
        timeout_seconds: int = 30,
        display_command: str | None = None,
        on_started: Callable[[str], None] | None = None,
    ) -> CommandExecutionResult:
        attempt_id = current_workflow_node_attempt_id.get() or str(uuid.uuid4())
        command_id = str(
            uuid.uuid5(
                uuid.NAMESPACE_URL,
                f"devops-control-plane:{attempt_id}:{display_command or command}",
            )
        )
        payload = CommandPushPayload(
            task_uuid=command_id,
            command=command,
            correlationId=command_id,
            timeoutSeconds=timeout_seconds,
        )
        self.command_store.enqueue(
            command_id=command_id,
            agent_id=agent_id,
            operation="shell.command",
            event="command.push",
            payload=payload.model_dump(),
            persisted_payload=(
                {
                    "task_uuid": command_id,
                    "correlationId": command_id,
                    "timeoutSeconds": timeout_seconds,
                    "displayCommand": display_command,
                }
                if display_command is not None
                else None
            ),
            encrypt_payload=display_command is not None,
            timeout_seconds=timeout_seconds,
        )
        if on_started is not None:
            on_started(command_id)
        row = await self.command_store.wait(command_id, timeout_seconds)
        completed = self.command_store.get_command_result(command_id) or row
        result = dict(completed.get("result") or {})
        if row.get("status") == "TimedOut":
            return CommandExecutionResult(
                exit_code=124,
                stdout=str(result.get("stdout") or ""),
                stderr=f"command timed out after {timeout_seconds} seconds",
                output_truncated=bool(result.get("outputTruncated")),
            )
        return CommandExecutionResult(
            exit_code=int(result.get("exitCode") if result.get("exitCode") is not None else 1),
            stdout=str(result.get("stdout") or ""),
            stderr=str(result.get("stderr") or ""),
            output_truncated=bool(result.get("outputTruncated")),
        )

    def get_result(self, command_id: str) -> CommandExecutionResult:
        row = self.command_store.get_command_result(command_id)
        result = dict((row or {}).get("result") or {})
        return CommandExecutionResult(
            exit_code=int(result.get("exitCode") if result.get("exitCode") is not None else 1),
            stdout=str(result.get("stdout") or ""),
            stderr=str(result.get("stderr") or ""),
            output_truncated=bool(result.get("outputTruncated")),
        )
