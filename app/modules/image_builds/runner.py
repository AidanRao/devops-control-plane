from __future__ import annotations

import asyncio
import base64
import logging
import re
import shlex
import uuid
from types import SimpleNamespace
from typing import Callable, Mapping, Protocol

logger = logging.getLogger(__name__)

from ...infrastructure.agent_execution import CommandExecutor
from ..agents.domain import CommandExecutionResult
from .domain import ImageBuild, ImageBuildStep
from ...shared.utils import utcnow

class DockerImageBuildRunner:
    _DIGEST_PATTERN = re.compile(
        r"\bdigest:\s*(sha256:[0-9a-f]{64})\b",
        re.IGNORECASE,
    )

    def __init__(self, executor: CommandExecutor) -> None:
        self.executor = executor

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
                dockerfile=shlex.quote(build.dockerfile_path),
                image=shlex.quote(build.resolved_image),
                labels=label_args,
                context=shlex.quote(build.build_context_dir),
            )
        else:
            build_command = (
                "cd {repo} && docker build -f {dockerfile} -t {image} {labels} {context}"
            ).format(
                repo=repo_dir,
                dockerfile=shlex.quote(build.dockerfile_path),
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
        ]
        if build.trigger_type in {"GithubWebhook", "ManualDelivery"} and build.commit_sha:
            commands.extend(
                [
                    (
                        "Checkout commit",
                        "cd {repo} && git checkout --detach {commit}".format(
                            repo=repo_dir,
                            commit=shlex.quote(build.commit_sha),
                        ),
                    ),
                    (
                        "Verify commit",
                        "cd {repo} && test \"$(git rev-parse HEAD)\" = {commit}".format(
                            repo=repo_dir,
                            commit=shlex.quote(build.commit_sha),
                        ),
                    ),
                ]
            )
        else:
            commands.extend(
                [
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
            )
        if registry_auth:
            commands.append(
                (
                    "Docker login",
                    self._docker_login_command(registry_auth),
                    self._docker_login_display_command(registry_auth),
                )
            )
        commands.append(("Build image", build_command))

        build_result: CommandExecutionResult | None = None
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
            if name == "Build image":
                build_result = result
        if build.multi_platform_build_enabled:
            self._add_skipped_step(build, "Push image")
            digest_result = build_result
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
            digest_result = result
        digest = self._capture_image_digest(build, digest_result)
        if not digest:
            build.status = "Failed"
            if record_progress:
                record_progress(build)
            return
        build.image_digest = digest
        build.status = "Succeeded"
        if record_progress:
            record_progress(build)

    def _git_auth_prefix(self, token: str) -> str:
        if not token:
            raise ValueError("GitHub App installation token is required")
        basic_auth = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        header = shlex.quote(f"Authorization: Basic {basic_auth}")
        return f"git -c http.https://github.com/.extraheader={header}"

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

    def _capture_image_digest(
        self,
        build: ImageBuild,
        result: CommandExecutionResult | None,
    ) -> str:
        output = "\n".join(
            value
            for value in (
                result.stdout if result is not None else "",
                result.stderr if result is not None else "",
            )
            if value
        )
        matches = self._DIGEST_PATTERN.findall(output)
        digest = matches[-1].lower() if matches else ""
        now = utcnow()
        build.steps.append(
            ImageBuildStep(
                id=str(uuid.uuid4()),
                build_id=build.id,
                name="Capture image digest",
                command="parse image digest from Docker publish output",
                status="Succeeded" if digest else "Failed",
                stdout=digest,
                stderr=(
                    "Docker image publish completed without a valid manifest digest in its output"
                    if not digest
                    else ""
                ),
                started_at=now,
                finished_at=now,
                exit_code=0 if digest else 1,
            )
        )
        return digest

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
