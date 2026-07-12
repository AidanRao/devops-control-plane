from __future__ import annotations

import asyncio
import base64
import logging
import shlex
import uuid
from types import SimpleNamespace
from typing import Callable, Mapping, Protocol

from ..schemas.rest import CreateCommandRequest
from ..schemas.ws import CommandPushPayload
from .domain import (
    CommandExecutionResult,
    Deployment,
    DeploymentStep,
    DockerService,
    ImageBuild,
    ImageBuildBranch,
    ImageBuildStep,
    ServiceEnvironment,
    utcnow,
)

logger = logging.getLogger(__name__)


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


class DockerDeploymentRunner:
    def __init__(self, executor: RuntimeOperationExecutor) -> None:
        self.executor = executor

    async def run(
        self,
        deployment: Deployment,
        service: DockerService,
        service_environment: ServiceEnvironment,
        registry_auth: Mapping[str, str] | None = None,
        record_progress: Callable[[Deployment], None] | None = None,
    ) -> None:
        image_pull_spec = self._image_pull_spec(deployment, registry_auth)
        result = await self._execute_operation(
            deployment,
            "Pull image",
            "image.pull",
            image_pull_spec,
            stored_spec=self._redact_operation_spec(image_pull_spec),
            timeout_seconds=300,
            record_progress=record_progress,
        )
        if result.status != "Succeeded":
            self._fail(deployment, record_progress)
            return

        network_names = [network.docker_name for network in service_environment.networks]
        if network_names:
            for network_name in network_names:
                result = await self._execute_operation(
                    deployment,
                    f"Ensure Docker network: {network_name}",
                    "network.ensure",
                    self._network_ensure_spec(network_name),
                    record_progress=record_progress,
                )
                if result.status != "Succeeded":
                    self._fail(deployment, record_progress)
                    return
        else:
            self._add_skipped_step(deployment, "Ensure Docker network", record_progress)

        result = await self._execute_operation(
            deployment,
            "Inspect old container",
            "container.inspect",
            self._container_inspect_spec(deployment),
            record_progress=record_progress,
        )
        if result.status != "Succeeded":
            self._fail(deployment, record_progress)
            return
        old_container_exists = bool(result.details.get("exists"))

        if old_container_exists:
            result = await self._execute_operation(
                deployment,
                "Stop old container",
                "container.stop",
                self._container_stop_spec(deployment),
                record_progress=record_progress,
            )
            if result.status != "Succeeded":
                self._fail(deployment, record_progress)
                return
            result = await self._execute_operation(
                deployment,
                "Remove old container",
                "container.remove",
                self._container_remove_spec(deployment),
                record_progress=record_progress,
            )
            if result.status != "Succeeded":
                self._fail(deployment, record_progress)
                return
        else:
            self._add_skipped_step(deployment, "Stop old container", record_progress)
            self._add_skipped_step(deployment, "Remove old container", record_progress)

        result = await self._execute_operation(
            deployment,
            "Run new container",
            "container.run",
            self._container_run_spec(service_environment, deployment.resolved_image),
            record_progress=record_progress,
        )
        if result.status != "Succeeded":
            self._fail(deployment, record_progress)
            return

        for network_name in network_names[1:]:
            result = await self._execute_operation(
                deployment,
                f"Connect Docker network: {network_name}",
                "network.connect",
                self._network_connect_spec(network_name, deployment.container_name),
                record_progress=record_progress,
            )
            if result.status != "Succeeded":
                self._fail(deployment, record_progress)
                return

        result = await self._execute_operation(
            deployment,
            "Verify container running",
            "container.verifyRunning",
            self._verify_running_spec(deployment),
            record_progress=record_progress,
        )
        if result.status != "Succeeded" or not result.details.get("running", True):
            self._fail(deployment, record_progress)
            return

        if service.health_check_port > 0:
            result = await self._execute_operation(
                deployment,
                "HTTP health check",
                "health.httpCheck",
                self._health_check_spec(deployment, service),
                timeout_seconds=(
                    service.health_check_timeout_seconds * service.health_check_retries
                    + service.health_check_interval_seconds * max(service.health_check_retries - 1, 0)
                ),
                record_progress=record_progress,
            )
            deployment.status = "Succeeded" if result.status == "Succeeded" else "Failed"
        else:
            self._add_skipped_step(deployment, "HTTP health check", record_progress)
            deployment.status = "Succeeded"
        if record_progress:
            record_progress(deployment)

    async def _execute_operation(
        self,
        deployment: Deployment,
        name: str,
        operation_type: str,
        spec: dict,
        stored_spec: dict | None = None,
        timeout_seconds: int = 30,
        record_progress: Callable[[Deployment], None] | None = None,
    ):
        completed = next(
            (
                item
                for item in reversed(deployment.steps)
                if item.name == name and item.status == "Succeeded"
            ),
            None,
        )
        if completed is not None:
            return SimpleNamespace(
                operationId=completed.operation_id,
                deploymentId=deployment.id,
                stepId=completed.id,
                agentId=deployment.target_agent_id,
                status="Succeeded",
                code=completed.result_code,
                message=completed.result_message,
                details=dict(completed.result_details or {}),
            )
        step = next(
            (
                item
                for item in reversed(deployment.steps)
                if item.name == name and item.status == "Running"
            ),
            None,
        )
        if step is None:
            step = DeploymentStep(
                id=str(uuid.uuid4()),
                deployment_id=deployment.id,
                name=name,
                status="Running",
                operation_id=str(uuid.uuid4()),
                operation_type=operation_type,
                operation_spec=stored_spec if stored_spec is not None else spec,
                started_at=utcnow(),
            )
            deployment.steps.append(step)
            if record_progress:
                record_progress(deployment)
        result = await self.executor.execute(
            agent_id=deployment.target_agent_id,
            operation_id=step.operation_id,
            deployment_id=deployment.id,
            step_id=step.id,
            step_name=name,
            operation_type=operation_type,
            spec=spec,
            timeout_seconds=timeout_seconds,
        )
        self._finish_step_from_runtime_result(step, result)
        if record_progress:
            record_progress(deployment)
        await self._ack_result(result)
        return result

    def _finish_step_from_runtime_result(self, step: DeploymentStep, result) -> None:
        step.status = result.status
        step.result_code = result.code
        step.result_message = result.message
        step.result_details = dict(result.details or {})
        step.stdout = result.message if result.status == "Succeeded" else ""
        step.stderr = result.message if result.status != "Succeeded" else ""
        step.exit_code = 0 if result.status == "Succeeded" else 1
        step.finished_at = utcnow()

    def _add_skipped_step(
        self,
        deployment: Deployment,
        name: str,
        record_progress: Callable[[Deployment], None] | None = None,
    ) -> None:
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
        if record_progress:
            record_progress(deployment)

    def _fail(
        self,
        deployment: Deployment,
        record_progress: Callable[[Deployment], None] | None = None,
    ) -> None:
        deployment.status = "Failed"
        if record_progress:
            record_progress(deployment)

    async def _ack_result(self, result) -> None:
        try:
            await self.executor.ack(result)
        except Exception:
            logger.exception(
                "failed to send runtime operation ack: operation_id=%s",
                getattr(result, "operationId", ""),
            )

    def _image_pull_spec(
        self,
        deployment: Deployment,
        registry_auth: Mapping[str, str] | None = None,
    ) -> dict:
        spec = {"image": deployment.resolved_image}
        if registry_auth:
            spec["registryAuth"] = dict(registry_auth)
        return spec

    def _redact_operation_spec(self, spec: dict) -> dict:
        redacted = dict(spec)
        registry_auth = redacted.get("registryAuth")
        if isinstance(registry_auth, Mapping):
            redacted["registryAuth"] = {
                **dict(registry_auth),
                "password": "***",
            }
        return redacted

    def _network_ensure_spec(self, docker_name: str) -> dict:
        return {"name": docker_name, "driver": "bridge"}

    def _container_inspect_spec(self, deployment: Deployment) -> dict:
        return {"containerName": deployment.container_name}

    def _container_stop_spec(self, deployment: Deployment) -> dict:
        return {"containerName": deployment.container_name, "timeoutSeconds": 10}

    def _container_remove_spec(self, deployment: Deployment) -> dict:
        return {"containerName": deployment.container_name, "force": False}

    def _network_connect_spec(self, network_name: str, container_name: str) -> dict:
        return {"networkName": network_name, "containerName": container_name}

    def _verify_running_spec(self, deployment: Deployment) -> dict:
        return {"containerName": deployment.container_name}

    def _health_check_spec(self, deployment: Deployment, service: DockerService) -> dict:
        return {
            "containerName": deployment.container_name,
            "url": f"http://127.0.0.1:{int(service.health_check_port)}{service.health_check_path}",
            "timeoutSeconds": int(service.health_check_timeout_seconds),
            "intervalSeconds": int(service.health_check_interval_seconds),
            "retries": int(service.health_check_retries),
        }

    def _container_run_spec(
        self,
        service_environment: ServiceEnvironment,
        resolved_image: str,
    ) -> dict:
        network_names = [network.docker_name for network in service_environment.networks]
        return {
            "containerName": service_environment.container_name,
            "image": resolved_image,
            "detach": True,
            "restartPolicy": service_environment.restart_policy,
            "ports": [self._parse_port(port) for port in service_environment.ports],
            "env": dict(service_environment.env),
            "volumes": [self._parse_volume(volume) for volume in service_environment.volumes],
            "networks": network_names[:1],
            "resources": {
                "memoryLimitMb": int(service_environment.memory_limit_mb),
                "cpuLimit": float(service_environment.cpu_limit),
            },
        }

    def _parse_port(self, value: str) -> dict:
        main = value
        protocol = "tcp"
        if "/" in value:
            main, protocol = value.rsplit("/", 1)
        port_parts = main.split(":")
        if len(port_parts) >= 2:
            host_port, container_port = port_parts[-2], port_parts[-1]
        else:
            host_port = port_parts[0]
            container_port = port_parts[0]
        return {
            "hostPort": int(host_port),
            "containerPort": int(container_port),
            "protocol": protocol or "tcp",
        }

    def _parse_volume(self, value: str) -> dict:
        parts = value.split(":")
        source = parts[0]
        target = parts[1] if len(parts) > 1 else ""
        mode = parts[2] if len(parts) > 2 else "rw"
        return {"source": source, "target": target, "mode": mode or "rw"}


class DockerImageBuildRunner:
    def __init__(self, executor: CommandExecutor) -> None:
        self.executor = executor

    async def list_remote_branches(
        self, agent_id: str, git_repository: str, git_token: str
    ) -> list[ImageBuildBranch]:
        auth = self._git_auth_prefix(git_token)
        kwargs = {"timeout_seconds": 60}
        if getattr(self.executor, "supports_display_commands", False):
            kwargs["display_command"] = "git ls-remote --heads <github-app-repository>"
        result = await self.executor.execute(
            agent_id,
            f"{auth} ls-remote --heads {shlex.quote(git_repository)}",
            **kwargs,
        )
        if result.exit_code != 0:
            message = result.stderr.strip() or result.stdout.strip() or "git ls-remote failed"
            raise ValueError(message)
        return self._parse_remote_branches(result.stdout)

    async def run(
        self,
        build: ImageBuild,
        service: DockerService,
        git_token: str,
        registry_auth: Mapping[str, str] | None = None,
        record_progress: Callable[[ImageBuild], None] | None = None,
    ) -> None:
        workspace = f"$HOME/.devops-control-plane/builds/{build.service_id}"
        repo_dir = f"{workspace}/repo"
        label_args = (
            "--label devops-control-plane.git.branch={branch} "
            '--label devops-control-plane.git.commit="$(git rev-parse HEAD)" '
            '--label devops-control-plane.git.commit_info="$(git log -1 --pretty=%s)" '
            '--label org.opencontainers.image.revision="$(git rev-parse HEAD)"'
        ).format(branch=shlex.quote(build.git_branch))
        if build.multi_platform_build_enabled:
            platforms = ",".join(build.build_platforms)
            build_command = (
                "cd {repo} && docker buildx build --platform {platforms} "
                "-f {dockerfile} -t {image} {labels} --push {context}"
            ).format(
                repo=repo_dir,
                platforms=shlex.quote(platforms),
                dockerfile=shlex.quote(service.dockerfile_path),
                image=shlex.quote(build.resolved_image),
                labels=label_args,
                context=shlex.quote(build.build_context_dir),
            )
        else:
            build_command = (
                "cd {repo} && docker build -f {dockerfile} -t {image} {labels} {context}"
            ).format(
                repo=repo_dir,
                dockerfile=shlex.quote(service.dockerfile_path),
                image=shlex.quote(build.resolved_image),
                labels=label_args,
                context=shlex.quote(build.build_context_dir),
            )
        git_auth = self._git_auth_prefix(git_token)
        commands = [
            ("Prepare workspace", f"mkdir -p {workspace}"),
            (
                "Sync repository",
                "if [ -d {repo}/.git ]; then cd {repo} && {git_auth} fetch --prune origin; "
                "else {git_auth} clone {git_repository} {repo}; fi".format(
                    repo=repo_dir,
                    git_auth=git_auth,
                    git_repository=shlex.quote(build.git_repository),
                ),
                "sync GitHub App repository",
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
                "cd {repo} && {git_auth} pull --ff-only origin {branch}".format(
                    repo=repo_dir,
                    git_auth=git_auth,
                    branch=shlex.quote(build.git_branch),
                ),
                "pull branch with GitHub App credential",
            ),
        ]
        if registry_auth:
            commands.append(
                (
                    "Docker login",
                    self._docker_login_command(registry_auth),
                    self._docker_login_display_command(registry_auth),
                )
            )
        commands.append(("Build image", build_command))

        for command_item in commands:
            name, command = command_item[:2]
            display_command = command_item[2] if len(command_item) > 2 else None
            timeout_seconds = (
                build.build_timeout_minutes * 60
                if name == "Build image"
                else 900
            )
            result = await self._execute_step(
                build,
                name,
                command,
                display_command=display_command,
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

    def _git_auth_prefix(self, token: str) -> str:
        if not token:
            raise ValueError("GitHub App installation token is required")
        basic_auth = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        header = shlex.quote(f"Authorization: Basic {basic_auth}")
        return f"git -c http.https://github.com/.extraheader={header}"

    def _parse_remote_branches(self, output: str) -> list[ImageBuildBranch]:
        branches: list[ImageBuildBranch] = []
        prefix = "refs/heads/"
        for line in output.splitlines():
            commit, separator, ref = line.strip().partition("\t")
            if not separator or not ref.startswith(prefix):
                continue
            branch = ref[len(prefix):].strip()
            commit_sha = commit.strip()
            if branch and commit_sha:
                branches.append(
                    ImageBuildBranch(
                        name=branch,
                        commit_sha=commit_sha,
                        short_commit=commit_sha[:7],
                    )
                )
        return branches

    async def _execute_step(
        self,
        build: ImageBuild,
        name: str,
        command: str,
        display_command: str | None = None,
        timeout_seconds: int = 900,
        record_progress: Callable[[ImageBuild], None] | None = None,
    ) -> CommandExecutionResult:
        completed = next(
            (
                item
                for item in reversed(build.steps)
                if item.name == name and item.status == "Succeeded"
            ),
            None,
        )
        if completed is not None:
            return CommandExecutionResult(
                exit_code=0,
                stdout=completed.stdout,
                stderr=completed.stderr,
            )
        step = ImageBuildStep(
            id=str(uuid.uuid4()),
            build_id=build.id,
            name=name,
            command=display_command if display_command is not None else command,
            status="Running",
            started_at=utcnow(),
        )
        build.steps.append(step)
        if record_progress:
            record_progress(build)
        kwargs = {"timeout_seconds": timeout_seconds}
        if display_command is not None and getattr(self.executor, "supports_display_commands", False):
            kwargs["display_command"] = display_command
        result = await self.executor.execute(build.agent_id, command, **kwargs)
        self._finish_step(step, "Succeeded" if result.exit_code == 0 else "Failed", result)
        if record_progress:
            record_progress(build)
        return result

    def _docker_login_command(self, registry_auth: Mapping[str, str]) -> str:
        registry_url = shlex.quote(str(registry_auth.get("registryUrl") or ""))
        username = shlex.quote(str(registry_auth.get("username") or ""))
        password = shlex.quote(str(registry_auth.get("password") or ""))
        return f"printf %s {password} | docker login {registry_url} --username {username} --password-stdin"

    def _docker_login_display_command(self, registry_auth: Mapping[str, str]) -> str:
        registry_url = str(registry_auth.get("registryUrl") or "")
        username = str(registry_auth.get("username") or "")
        return f"docker login {registry_url} --username {username} --password-stdin"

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
    supports_display_commands = True

    async def execute(
        self,
        agent_id: str,
        command: str,
        timeout_seconds: int = 30,
        display_command: str | None = None,
    ) -> CommandExecutionResult:
        from ..services.commands import create_command, get_command_status
        from ..ws.manager import manager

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
