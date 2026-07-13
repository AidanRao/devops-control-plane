from __future__ import annotations

import base64
import shlex
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import PurePosixPath
from typing import Callable, Optional

from ..agents.domain import CommandExecutionResult
from .domain import SUPPORTED_BUILD_PLATFORMS
from ...shared.utils import utcnow


TASK_STATUSES = {"Pending", "Running", "Succeeded", "Failed"}
ITEM_STATUSES = TASK_STATUSES | {"Skipped"}
MESSAGE_LIMIT = 4096


@dataclass(frozen=True)
class BuildPrecheckInput:
    agent_id: str
    github_installation_id: int
    github_repository_id: int
    github_repository_full_name: str
    git_ref: str
    dockerfile_path: str
    build_context_dir: str
    multi_platform_enabled: bool = False
    platforms: list[str] = field(default_factory=list)


@dataclass
class BuildPrecheckItem:
    key: str
    status: str = "Pending"
    message: str = ""


@dataclass
class BuildPrecheckGroup:
    key: str
    status: str = "Pending"
    items: list[BuildPrecheckItem] = field(default_factory=list)


def create_precheck_groups() -> list[BuildPrecheckGroup]:
    return [
        BuildPrecheckGroup(
            key="agent",
            items=[
                BuildPrecheckItem("agent_online"),
                BuildPrecheckItem("docker_available"),
                BuildPrecheckItem("buildx_available"),
            ],
        ),
        BuildPrecheckGroup(
            key="git",
            items=[
                BuildPrecheckItem("git_accessible"),
                BuildPrecheckItem("git_ref_exists"),
                BuildPrecheckItem("git_checkout"),
            ],
        ),
        BuildPrecheckGroup(
            key="build",
            items=[
                BuildPrecheckItem("dockerfile_exists"),
                BuildPrecheckItem("context_directory_exists"),
                BuildPrecheckItem("dockerfile_context_compatible"),
            ],
        ),
    ]


@dataclass
class BuildPrecheckTask:
    id: str
    input: BuildPrecheckInput
    status: str = "Pending"
    groups: list[BuildPrecheckGroup] = field(default_factory=create_precheck_groups)
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
    finished_at: datetime | None = None
    progress_callback: Callable[[BuildPrecheckTask], None] | None = field(
        default=None, repr=False, compare=False
    )


class InMemoryBuildPrecheckStore:
    def __init__(self) -> None:
        self._tasks: dict[str, BuildPrecheckTask] = {}
        self._lock = threading.RLock()

    def save(self, task: BuildPrecheckTask) -> BuildPrecheckTask:
        with self._lock:
            self.prune()
            self._tasks[task.id] = task
            if task.progress_callback is not None:
                task.progress_callback(task)
            return task

    def get(self, task_id: str) -> Optional[BuildPrecheckTask]:
        with self._lock:
            self.prune()
            return self._tasks.get(task_id)

    def prune(self) -> None:
        now = utcnow()
        expired = [
            task_id
            for task_id, task in self._tasks.items()
            if task.finished_at is not None
            and now - task.finished_at > timedelta(minutes=30)
        ]
        for task_id in expired:
            self._tasks.pop(task_id, None)


class BuildPrecheckService:
    def __init__(
        self,
        store: InMemoryBuildPrecheckStore,
        executor,
        agent_exists: Callable[[str], bool],
        agent_online: Callable[[str], bool],
        github_credentials=None,
    ) -> None:
        self.store = store
        self.executor = executor
        self.agent_exists = agent_exists
        self.agent_online = agent_online
        self.github_credentials = github_credentials

    def start(self, request: BuildPrecheckInput) -> BuildPrecheckTask:
        if not self.agent_exists(request.agent_id):
            raise KeyError("agent not found")
        request = validate_precheck_input(request)
        task = BuildPrecheckTask(id=str(uuid.uuid4()), input=request)
        self.store.save(task)
        return task

    def get(self, task_id: str) -> Optional[BuildPrecheckTask]:
        return self.store.get(task_id)

    async def run(
        self,
        task_id: str,
        progress_callback: Callable[[BuildPrecheckTask], None] | None = None,
    ) -> BuildPrecheckTask:
        task = self.store.get(task_id)
        if task is None:
            raise KeyError("build precheck not found")
        if task.status in {"Succeeded", "Failed"}:
            return task

        task.progress_callback = progress_callback
        task.status = "Running"
        task.updated_at = utcnow()
        self.store.save(task)
        workspace = f"$HOME/.devops-control-plane/prechecks/{task.id}"
        repo = f"{workspace}/repo"
        cleanup_required = False

        try:
            if not await self._run_agent_online(task):
                return self._fail_task(task)
            if not await self._run_command_item(task, "docker_available", "docker version"):
                return self._fail_task(task)
            if not await self._run_buildx_item(task):
                return self._fail_task(task)

            request = task.input
            if self.github_credentials is None:
                raise RuntimeError("GitHub App credential provider is not configured")
            credential = self.github_credentials.issue_repository_credential(
                request.github_installation_id,
                request.github_repository_id,
                request.github_repository_full_name,
            )
            repository = credential.clone_url
            basic_auth = base64.b64encode(
                f"x-access-token:{credential.token}".encode()
            ).decode()
            git = (
                "git -c http.https://github.com/.extraheader="
                f"{shlex.quote('Authorization: Basic ' + basic_auth)}"
            )
            ref = request.git_ref
            dockerfile = request.dockerfile_path
            context = request.build_context_dir
            if not await self._run_command_item(
                task,
                "git_accessible",
                f"{git} ls-remote {shlex.quote(repository)}",
                display_command="git ls-remote <github-app-repository>",
            ):
                return self._fail_task(task)
            if not await self._run_command_item(
                task,
                "git_ref_exists",
                (
                    f"{git} ls-remote {shlex.quote(repository)} "
                    f"{shlex.quote('refs/heads/' + ref)} "
                    f"{shlex.quote('refs/tags/' + ref)}"
                ),
                display_command="git ls-remote <github-app-repository> <ref>",
            ):
                return self._fail_task(task)
            cleanup_required = True
            if not await self._run_command_item(
                task,
                "git_checkout",
                (
                    f"rm -rf {workspace} && mkdir -p {repo} && cd {repo} && "
                    f"git init && git remote add origin {shlex.quote(repository)} && "
                    f"({git} fetch --depth 1 origin {shlex.quote('refs/heads/' + ref)} "
                    f"|| {git} fetch --depth 1 origin {shlex.quote('refs/tags/' + ref)}) "
                    "&& git checkout --detach FETCH_HEAD"
                ),
                display_command="checkout GitHub App repository",
            ):
                return self._fail_task(task)
            if not await self._run_command_item(
                task,
                "dockerfile_exists",
                f"cd {repo} && test -f {shlex.quote(dockerfile)}",
            ):
                return self._fail_task(task)
            if not await self._run_command_item(
                task,
                "context_directory_exists",
                f"cd {repo} && test -d {shlex.quote(context)}",
            ):
                return self._fail_task(task)
            platform_arg = ""
            if request.multi_platform_enabled:
                platform_arg = f"--platform {shlex.quote(','.join(request.platforms))} "
            if not await self._run_command_item(
                task,
                "dockerfile_context_compatible",
                (
                    f"cd {repo} && docker buildx build --check "
                    f"{platform_arg}-f {shlex.quote(dockerfile)} {shlex.quote(context)}"
                ),
            ):
                return self._fail_task(task)

            task.status = "Succeeded"
            task.finished_at = utcnow()
            task.updated_at = task.finished_at
            self._refresh_group_statuses(task)
            self.store.save(task)
            return task
        finally:
            if cleanup_required:
                await self.executor.execute(
                    task.input.agent_id,
                    f"rm -rf {workspace}",
                    timeout_seconds=30,
                )

    async def _run_agent_online(self, task: BuildPrecheckTask) -> bool:
        item = self._item(task, "agent_online")
        item.status = "Running"
        self._refresh_group_statuses(task)
        self.store.save(task)
        if self.agent_online(task.input.agent_id):
            item.status = "Succeeded"
            self._refresh_group_statuses(task)
            self.store.save(task)
            return True
        item.status = "Failed"
        item.message = "agent is offline"
        self._skip_remaining(task, item.key)
        self.store.save(task)
        return False

    async def _run_buildx_item(self, task: BuildPrecheckTask) -> bool:
        item = self._item(task, "buildx_available")
        item.status = "Running"
        self.store.save(task)
        result = await self.executor.execute(
            task.input.agent_id,
            "docker buildx version",
            timeout_seconds=30,
        )
        if result.exit_code != 0:
            self._fail_item(task, item, result)
            return False
        if task.input.multi_platform_enabled:
            result = await self.executor.execute(
                task.input.agent_id,
                "docker buildx inspect --bootstrap",
                timeout_seconds=30,
            )
            if result.exit_code != 0:
                self._fail_item(task, item, result)
                return False
            available = _parse_buildx_platforms(result.stdout)
            missing = [platform for platform in task.input.platforms if platform not in available]
            if missing:
                self._fail_item(
                    task,
                    item,
                    CommandExecutionResult(
                        1,
                        stdout=result.stdout,
                        stderr=f"unsupported build platform: {missing[0]}",
                    ),
                )
                return False
        item.status = "Succeeded"
        self._refresh_group_statuses(task)
        self.store.save(task)
        return True

    async def _run_command_item(
        self,
        task: BuildPrecheckTask,
        key: str,
        command: str,
        display_command: str | None = None,
    ) -> bool:
        item = self._item(task, key)
        item.status = "Running"
        self.store.save(task)
        kwargs = {"timeout_seconds": 30}
        if display_command is not None and getattr(self.executor, "supports_display_commands", False):
            kwargs["display_command"] = display_command
        result = await self.executor.execute(task.input.agent_id, command, **kwargs)
        if result.exit_code != 0:
            self._fail_item(task, item, result)
            return False
        item.status = "Succeeded"
        self._refresh_group_statuses(task)
        self.store.save(task)
        return True

    def _fail_item(
        self,
        task: BuildPrecheckTask,
        item: BuildPrecheckItem,
        result: CommandExecutionResult,
    ) -> None:
        item.status = "Failed"
        item.message = _failure_message(result)
        self._skip_remaining(task, item.key)
        self.store.save(task)

    def _fail_task(self, task: BuildPrecheckTask) -> BuildPrecheckTask:
        task.status = "Failed"
        task.finished_at = utcnow()
        task.updated_at = task.finished_at
        self._refresh_group_statuses(task)
        self.store.save(task)
        return task

    def _item(self, task: BuildPrecheckTask, key: str) -> BuildPrecheckItem:
        for group in task.groups:
            for item in group.items:
                if item.key == key:
                    return item
        raise KeyError(f"unknown precheck item: {key}")

    def _skip_remaining(self, task: BuildPrecheckTask, failed_key: str) -> None:
        seen_failed = False
        for group in task.groups:
            for item in group.items:
                if item.key == failed_key:
                    seen_failed = True
                    continue
                if seen_failed and item.status == "Pending":
                    item.status = "Skipped"
        self._refresh_group_statuses(task)

    def _refresh_group_statuses(self, task: BuildPrecheckTask) -> None:
        for group in task.groups:
            statuses = {item.status for item in group.items}
            if "Failed" in statuses:
                group.status = "Failed"
            elif "Running" in statuses:
                group.status = "Running"
            elif statuses == {"Succeeded"}:
                group.status = "Succeeded"
            elif statuses <= {"Skipped"}:
                group.status = "Failed"
            else:
                group.status = "Pending"


def validate_precheck_input(request: BuildPrecheckInput) -> BuildPrecheckInput:
    dockerfile_path = validate_repository_path(request.dockerfile_path, "dockerfile path")
    build_context_dir = validate_repository_path(
        request.build_context_dir,
        "build context directory",
    )
    platforms = list(dict.fromkeys(request.platforms or []))
    if request.multi_platform_enabled:
        if not platforms:
            raise ValueError("at least one build platform is required")
        unsupported = [
            platform for platform in platforms if platform not in SUPPORTED_BUILD_PLATFORMS
        ]
        if unsupported:
            raise ValueError(f"unsupported build platform: {unsupported[0]}")
    else:
        platforms = []
    return BuildPrecheckInput(
        agent_id=request.agent_id.strip(),
        github_installation_id=int(request.github_installation_id or 0),
        github_repository_id=int(request.github_repository_id or 0),
        github_repository_full_name=request.github_repository_full_name.strip().strip("/"),
        git_ref=request.git_ref.strip(),
        dockerfile_path=dockerfile_path,
        build_context_dir=build_context_dir,
        multi_platform_enabled=bool(request.multi_platform_enabled),
        platforms=platforms,
    )


def validate_repository_path(value: str, label: str) -> str:
    cleaned = value.strip()
    path = PurePosixPath(cleaned)
    if not cleaned or path.is_absolute() or ".." in path.parts:
        raise ValueError(f"{label} must stay inside the repository")
    return cleaned


def _failure_message(result: CommandExecutionResult) -> str:
    message = result.stderr.strip() or result.stdout.strip() or "precheck command failed"
    return message[-MESSAGE_LIMIT:]


def _parse_buildx_platforms(output: str) -> set[str]:
    platforms: set[str] = set()
    for line in output.splitlines():
        label, separator, values = line.partition(":")
        if separator and label.strip().lower() == "platforms":
            platforms.update(platform.strip() for platform in values.split(",") if platform.strip())
    return platforms
