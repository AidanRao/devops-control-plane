from __future__ import annotations

import asyncio
import shlex
import uuid
from typing import Awaitable, Callable, Optional, Protocol

from ..schemas.rest import CreateCommandRequest
from ..schemas.ws import CommandPushPayload
from .domain import CommandExecutionResult, Deployment, DeploymentStep, DockerService, utcnow


class CommandExecutor(Protocol):
    async def execute(
        self,
        agent_id: str,
        command: str,
        timeout_seconds: int = 30,
    ) -> CommandExecutionResult:
        ...


class DockerDeploymentRunner:
    def __init__(
        self,
        executor: CommandExecutor,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.executor = executor
        self.sleep = sleep

    async def run(self, deployment: Deployment, service: DockerService) -> None:
        result = await self._execute_step(
            deployment,
            "Pull image",
            f"docker pull {shlex.quote(deployment.resolved_image)}",
        )
        if result.exit_code != 0:
            deployment.status = "Failed"
            return

        result = await self._execute_step(
            deployment,
            "Inspect old container",
            f"docker inspect {shlex.quote(deployment.container_name)}",
        )
        old_container_exists = result.exit_code == 0

        if old_container_exists:
            result = await self._execute_step(
                deployment,
                "Stop old container",
                f"docker stop {shlex.quote(deployment.container_name)}",
            )
            if result.exit_code != 0:
                deployment.status = "Failed"
                return
            result = await self._execute_step(
                deployment,
                "Remove old container",
                f"docker rm {shlex.quote(deployment.container_name)}",
            )
            if result.exit_code != 0:
                deployment.status = "Failed"
                return
        else:
            self._add_skipped_step(deployment, "Stop old container")
            self._add_skipped_step(deployment, "Remove old container")

        result = await self._execute_step(
            deployment,
            "Run new container",
            self._docker_run_command(service, deployment.resolved_image),
        )
        if result.exit_code != 0:
            deployment.status = "Failed"
            return

        result = await self._execute_step(
            deployment,
            "Verify container running",
            "docker inspect --format '{{.State.Running}}' "
            f"{shlex.quote(deployment.container_name)}",
        )
        if result.exit_code != 0 or result.stdout.strip().lower() != "true":
            deployment.status = "Failed"
            return

        if service.health_check_port > 0:
            deployment.status = "Succeeded" if await self._run_health_check(deployment, service) else "Failed"
        else:
            self._add_skipped_step(deployment, "HTTP health check")
            deployment.status = "Succeeded"

    async def _run_health_check(self, deployment: Deployment, service: DockerService) -> bool:
        url = f"http://127.0.0.1:{int(service.health_check_port)}{service.health_check_path}"
        timeout = int(service.health_check_timeout_seconds)
        curl_command = (
            f"docker exec {shlex.quote(deployment.container_name)} "
            f"curl -fsS --max-time {timeout} "
            f"{shlex.quote(url)}"
        )
        wget_command = (
            f"docker exec {shlex.quote(deployment.container_name)} "
            f"wget -q -O - -T {timeout} "
            f"{shlex.quote(url)}"
        )
        command = (
            f"{curl_command} || {wget_command}"
        )
        step = DeploymentStep(
            id=str(uuid.uuid4()),
            deployment_id=deployment.id,
            name="HTTP health check",
            command=command,
            status="Running",
            started_at=utcnow(),
        )
        deployment.steps.append(step)

        last_result: Optional[CommandExecutionResult] = None
        for attempt in range(service.health_check_retries):
            last_result = await self.executor.execute(
                deployment.target_agent_id,
                command,
                timeout_seconds=service.health_check_timeout_seconds,
            )
            if last_result.exit_code == 0:
                self._finish_step(step, "Succeeded", last_result)
                return True
            if attempt < service.health_check_retries - 1:
                await self.sleep(service.health_check_interval_seconds)

        self._finish_step(
            step,
            "Failed",
            last_result or CommandExecutionResult(exit_code=1, stderr="health check failed"),
        )
        return False

    async def _execute_step(
        self,
        deployment: Deployment,
        name: str,
        command: str,
        timeout_seconds: int = 30,
    ) -> CommandExecutionResult:
        step = DeploymentStep(
            id=str(uuid.uuid4()),
            deployment_id=deployment.id,
            name=name,
            command=command,
            status="Running",
            started_at=utcnow(),
        )
        deployment.steps.append(step)
        result = await self.executor.execute(
            deployment.target_agent_id,
            command,
            timeout_seconds=timeout_seconds,
        )
        status = "Succeeded" if result.exit_code == 0 else "Failed"
        if name == "Inspect old container":
            status = "Succeeded"
        self._finish_step(step, status, result)
        return result

    def _finish_step(
        self,
        step: DeploymentStep,
        status: str,
        result: CommandExecutionResult,
    ) -> None:
        step.status = status
        step.stdout = result.stdout or ""
        step.stderr = result.stderr or ""
        step.exit_code = result.exit_code
        step.finished_at = utcnow()

    def _add_skipped_step(self, deployment: Deployment, name: str) -> None:
        now = utcnow()
        deployment.steps.append(
            DeploymentStep(
                id=str(uuid.uuid4()),
                deployment_id=deployment.id,
                name=name,
                status="Skipped",
                started_at=now,
                finished_at=now,
            )
        )

    def _docker_run_command(self, service: DockerService, resolved_image: str) -> str:
        parts = ["docker", "run", "-d", "--name", service.container_name]
        if service.restart_policy:
            parts.extend(["--restart", service.restart_policy])
        for port in service.ports:
            parts.extend(["-p", port])
        for key, value in service.env.items():
            parts.extend(["-e", f"{key}={value}"])
        for volume in service.volumes:
            parts.extend(["-v", volume])
        if service.network:
            parts.extend(["--network", service.network])
        parts.append(resolved_image)
        return " ".join(shlex.quote(part) for part in parts)


class AgentCommandExecutor:
    async def execute(
        self,
        agent_id: str,
        command: str,
        timeout_seconds: int = 30,
    ) -> CommandExecutionResult:
        from ..services.commands import create_command, get_command_status
        from ..ws.manager import manager

        task_uuid = create_command(
            CreateCommandRequest(
                targets=[agent_id],
                command=command,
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
