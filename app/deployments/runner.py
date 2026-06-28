from __future__ import annotations

import asyncio
import shlex
import uuid
from typing import Awaitable, Callable, Optional, Protocol

from ..schemas.rest import CreateCommandRequest
from ..schemas.ws import CommandPushPayload
from .domain import (
    CommandExecutionResult,
    Deployment,
    DeploymentStep,
    DockerService,
    ImageBuild,
    ImageBuildStep,
    utcnow,
)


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

        network_names = [network.docker_name for network in service.networks]
        if network_names:
            for network_name in network_names:
                result = await self._execute_step(
                    deployment,
                    f"Ensure Docker network: {network_name}",
                    self._docker_network_command(network_name),
                )
                if result.exit_code != 0:
                    deployment.status = "Failed"
                    return
        else:
            self._add_skipped_step(deployment, "Ensure Docker network")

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

        for network_name in network_names[1:]:
            result = await self._execute_step(
                deployment,
                f"Connect Docker network: {network_name}",
                self._docker_network_connect_command(network_name, deployment.container_name),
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

    def _docker_network_command(self, docker_name: str) -> str:
        quoted = shlex.quote(docker_name)
        return (
            f"docker network inspect {quoted} || "
            f"docker network create --driver bridge {quoted}"
        )

    def _docker_network_connect_command(self, docker_name: str, container_name: str) -> str:
        return (
            f"docker network connect {shlex.quote(docker_name)} "
            f"{shlex.quote(container_name)}"
        )

    def _docker_run_command(self, service: DockerService, resolved_image: str) -> str:
        parts = ["docker", "run", "-d", "--name", service.container_name]
        if service.restart_policy:
            parts.extend(["--restart", service.restart_policy])
        if service.memory_limit_mb > 0:
            parts.extend(["--memory", f"{int(service.memory_limit_mb)}m"])
        if service.cpu_limit > 0:
            parts.extend(["--cpus", str(service.cpu_limit)])
        for port in service.ports:
            parts.extend(["-p", port])
        for key, value in service.env.items():
            parts.extend(["-e", f"{key}={value}"])
        for volume in service.volumes:
            parts.extend(["-v", volume])
        if service.networks:
            parts.extend(["--network", service.networks[0].docker_name])
        parts.append(resolved_image)
        return " ".join(shlex.quote(part) for part in parts)


class DockerImageBuildRunner:
    def __init__(self, executor: CommandExecutor) -> None:
        self.executor = executor

    async def list_remote_branches(self, agent_id: str, git_repository: str) -> list[str]:
        result = await self.executor.execute(
            agent_id,
            f"git ls-remote --heads {shlex.quote(git_repository)}",
            timeout_seconds=60,
        )
        if result.exit_code != 0:
            message = result.stderr.strip() or result.stdout.strip() or "git ls-remote failed"
            raise ValueError(message)
        return self._parse_remote_branches(result.stdout)

    async def run(
        self,
        build: ImageBuild,
        service: DockerService,
        record_progress: Callable[[ImageBuild], None] | None = None,
    ) -> None:
        workspace = f"$HOME/.devops-control-plane/builds/{build.service_id}"
        repo_dir = f"{workspace}/repo"
        if build.multi_platform_build_enabled:
            platforms = ",".join(build.build_platforms)
            build_command = (
                "cd {repo} && docker buildx build --platform {platforms} "
                "-f {dockerfile} -t {image} --push {context}"
            ).format(
                repo=repo_dir,
                platforms=shlex.quote(platforms),
                dockerfile=shlex.quote(service.dockerfile_path),
                image=shlex.quote(build.resolved_image),
                context=shlex.quote(build.build_context_dir),
            )
        else:
            build_command = (
                "cd {repo} && docker build -f {dockerfile} -t {image} {context}"
            ).format(
                repo=repo_dir,
                dockerfile=shlex.quote(service.dockerfile_path),
                image=shlex.quote(build.resolved_image),
                context=shlex.quote(build.build_context_dir),
            )
        commands = [
            ("Prepare workspace", f"mkdir -p {workspace}"),
            (
                "Sync repository",
                "if [ -d {repo}/.git ]; then cd {repo} && git fetch --prune origin; "
                "else git clone {git_repository} {repo}; fi".format(
                    repo=repo_dir,
                    git_repository=shlex.quote(build.git_repository),
                ),
            ),
            (
                "Checkout branch",
                "cd {repo} && git checkout {branch}".format(
                    repo=repo_dir,
                    branch=shlex.quote(build.git_branch),
                ),
            ),
            (
                "Pull branch",
                "cd {repo} && git pull --ff-only origin {branch}".format(
                    repo=repo_dir,
                    branch=shlex.quote(build.git_branch),
                ),
            ),
            ("Build image", build_command),
        ]

        for name, command in commands:
            timeout_seconds = (
                build.build_timeout_minutes * 60
                if name == "Build image"
                else 900
            )
            result = await self._execute_step(
                build,
                name,
                command,
                timeout_seconds=timeout_seconds,
                record_progress=record_progress,
            )
            if result.exit_code != 0:
                build.status = "Failed"
                if record_progress:
                    record_progress(build)
                return
        if build.multi_platform_build_enabled:
            self._add_skipped_step(build, "Push image")
            if record_progress:
                record_progress(build)
        else:
            result = await self._execute_step(
                build,
                "Push image",
                f"docker push {shlex.quote(build.resolved_image)}",
                timeout_seconds=900,
                record_progress=record_progress,
            )
            if result.exit_code != 0:
                build.status = "Failed"
                if record_progress:
                    record_progress(build)
                return
        build.status = "Succeeded"
        if record_progress:
            record_progress(build)

    def _parse_remote_branches(self, output: str) -> list[str]:
        branches: list[str] = []
        prefix = "refs/heads/"
        for line in output.splitlines():
            _commit, separator, ref = line.strip().partition("\t")
            if not separator or not ref.startswith(prefix):
                continue
            branch = ref[len(prefix):].strip()
            if branch:
                branches.append(branch)
        return branches

    async def _execute_step(
        self,
        build: ImageBuild,
        name: str,
        command: str,
        timeout_seconds: int = 900,
        record_progress: Callable[[ImageBuild], None] | None = None,
    ) -> CommandExecutionResult:
        step = ImageBuildStep(
            id=str(uuid.uuid4()),
            build_id=build.id,
            name=name,
            command=command,
            status="Running",
            started_at=utcnow(),
        )
        build.steps.append(step)
        if record_progress:
            record_progress(build)
        result = await self.executor.execute(
            build.agent_id,
            command,
            timeout_seconds=timeout_seconds,
        )
        self._finish_step(step, "Succeeded" if result.exit_code == 0 else "Failed", result)
        if record_progress:
            record_progress(build)
        return result

    def _add_skipped_step(self, build: ImageBuild, name: str) -> None:
        now = utcnow()
        build.steps.append(
            ImageBuildStep(
                id=str(uuid.uuid4()),
                build_id=build.id,
                name=name,
                status="Skipped",
                started_at=now,
                finished_at=now,
            )
        )

    def _finish_step(
        self,
        step: ImageBuildStep,
        status: str,
        result: CommandExecutionResult,
    ) -> None:
        step.status = status
        step.stdout = result.stdout or ""
        step.stderr = result.stderr or ""
        step.exit_code = result.exit_code
        step.finished_at = utcnow()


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
