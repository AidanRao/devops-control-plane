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

class CommandExecutor(Protocol):
    async def execute(
        self,
        agent_id: str,
        command: str,
        timeout_seconds: int = 30,
        display_command: str | None = None,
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

    def __init__(self, command_store) -> None:
        self.command_store = command_store

    async def execute(
        self,
        agent_id: str,
        command: str,
        timeout_seconds: int = 30,
        display_command: str | None = None,
    ) -> CommandExecutionResult:
        task_id = self.command_store.task_id_for_resource("")
        command_id = str(
            uuid.uuid5(
                uuid.NAMESPACE_URL,
                f"devops-control-plane:{task_id}:{display_command or command}",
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
            task_id=task_id,
            agent_id=agent_id,
            operation="shell.command",
            event="command.push",
            payload=payload.model_dump(),
            timeout_seconds=timeout_seconds,
        )
        row = await self.command_store.wait(command_id, timeout_seconds)
        result = dict(row.get("result") or {})
        self.command_store.finish_ad_hoc_task(
            task_id,
            row.get("status") == "Succeeded",
            result,
        )
        if row.get("status") == "TimedOut":
            return CommandExecutionResult(
                exit_code=124,
                stdout=str(result.get("stdout") or ""),
                stderr=f"command timed out after {timeout_seconds} seconds",
            )
        return CommandExecutionResult(
            exit_code=int(result.get("exitCode") if result.get("exitCode") is not None else 1),
            stdout=str(result.get("stdout") or ""),
            stderr=str(result.get("stderr") or ""),
        )
