from __future__ import annotations

import asyncio
import uuid

from .schemas import CommandPushPayload
from .domain import CommandExecutionResult
from .schemas import CreateCommandRequest
from .connection_manager import manager
from .service import create_command, get_command_status

class AgentCommandExecutor:
    supports_display_commands = True

    async def execute(
        self,
        agent_id: str,
        command: str,
        timeout_seconds: int = 30,
        display_command: str | None = None,
    ) -> CommandExecutionResult:
        task_uuid = create_command(
            CreateCommandRequest(
                targets=[agent_id],
                command=display_command if display_command is not None else command,
                timeoutSeconds=timeout_seconds,
            )
        )
        payload = CommandPushPayload(
            task_uuid=task_uuid,
            command=command,
            correlationId=str(uuid.uuid4()),
            timeoutSeconds=timeout_seconds,
        )
        await manager.send_event(agent_id, "command.push", payload.model_dump())

        deadline = asyncio.get_running_loop().time() + timeout_seconds
        last_stdout = ""
        last_stderr = ""
        while asyncio.get_running_loop().time() < deadline:
            status = get_command_status(task_uuid)
            if status and status.results:
                result = status.results[0]
                last_stdout = result.stdout or ""
                last_stderr = result.stderr or ""
                if status.status in {"Succeeded", "Failed"}:
                    return CommandExecutionResult(
                        exit_code=result.exitCode if result.exitCode is not None else 1,
                        stdout=last_stdout,
                        stderr=last_stderr,
                    )
            await asyncio.sleep(0.2)

        return CommandExecutionResult(
            exit_code=124,
            stdout=last_stdout,
            stderr=f"command timed out after {timeout_seconds} seconds",
        )


