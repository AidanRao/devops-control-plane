from __future__ import annotations

import base64
import shlex
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from .domain import SUPPORTED_BUILD_PLATFORMS


PRECHECK_ITEM_KEYS = (
    "agent_online",
    "docker_available",
    "buildx_available",
    "git_accessible",
    "git_ref_exists",
    "git_checkout",
    "dockerfile_exists",
    "context_directory_exists",
    "dockerfile_context_compatible",
)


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


class BuildPrecheckCommandFactory:
    """Builds one durable Agent command for each visible precheck item."""

    @staticmethod
    def workspace(workflow_run_id: str) -> tuple[str, str]:
        root = f"$HOME/.devops-control-plane/prechecks/{workflow_run_id}"
        return root, f"{root}/repo"

    def command(
        self,
        item_key: str,
        request: BuildPrecheckInput,
        workflow_run_id: str,
        *,
        repository: str = "",
        token: str = "",
    ) -> tuple[str, str, int]:
        workspace, repo = self.workspace(workflow_run_id)
        if item_key == "docker_available":
            return "docker version", "check Docker availability", 30
        if item_key == "buildx_available":
            return self._buildx_command(request)

        ref = request.git_ref
        git = self._git_auth_prefix(token) if item_key.startswith("git_") else ""
        quoted_repository = shlex.quote(repository)
        if item_key == "git_accessible":
            return (
                f"{git} ls-remote {quoted_repository}",
                "git ls-remote <github-app-repository>",
                30,
            )
        if item_key == "git_ref_exists":
            return (
                f"{git} ls-remote {quoted_repository} "
                f"{shlex.quote('refs/heads/' + ref)} "
                f"{shlex.quote('refs/tags/' + ref)} | grep -q .",
                "git ls-remote <github-app-repository> <ref>",
                30,
            )
        if item_key == "git_checkout":
            checkout = (
                f"rm -rf {workspace} && mkdir -p {repo} && cd {repo} && "
                f"git init && git remote add origin {quoted_repository} && "
                f"({git} fetch --depth 1 origin {shlex.quote('refs/heads/' + ref)} "
                f"|| {git} fetch --depth 1 origin {shlex.quote('refs/tags/' + ref)}) "
                "&& git checkout --detach FETCH_HEAD"
            )
            return (
                self._cleanup_on_failure(checkout, workspace),
                "checkout GitHub App repository",
                60,
            )
        if item_key == "dockerfile_exists":
            return (
                self._cleanup_on_failure(
                    f"cd {repo} && test -f {shlex.quote(request.dockerfile_path)}",
                    workspace,
                ),
                f"check {request.dockerfile_path}",
                30,
            )
        if item_key == "context_directory_exists":
            return (
                self._cleanup_on_failure(
                    f"cd {repo} && test -d {shlex.quote(request.build_context_dir)}",
                    workspace,
                ),
                f"check build context {request.build_context_dir}",
                30,
            )
        if item_key == "dockerfile_context_compatible":
            platform_arg = (
                f"--platform {shlex.quote(','.join(request.platforms))} "
                if request.multi_platform_enabled
                else ""
            )
            command = (
                f"trap {shlex.quote('rm -rf ' + workspace)} EXIT; cd {repo} && "
                f"docker buildx build --check {platform_arg}"
                f"-f {shlex.quote(request.dockerfile_path)} "
                f"{shlex.quote(request.build_context_dir)}"
            )
            return command, "validate Dockerfile and build context", 60
        raise KeyError(f"unknown build precheck item: {item_key}")

    @staticmethod
    def _cleanup_on_failure(command: str, workspace: str) -> str:
        return (
            f"{command} || {{ status=$?; rm -rf {workspace}; exit $status; }}"
        )

    @staticmethod
    def _buildx_command(request: BuildPrecheckInput) -> tuple[str, str, int]:
        if not request.multi_platform_enabled:
            return "docker buildx version", "check Docker buildx availability", 30
        checks = " && ".join(
            "printf '%s\\n' \"$platforms\" | tr ',' '\\n' | "
            f"sed 's/^[[:space:]]*//;s/[[:space:]]*$//' | grep -Fx {shlex.quote(platform)}"
            for platform in request.platforms
        )
        command = (
            "docker buildx version && "
            "platforms=$(docker buildx inspect --bootstrap | "
            "sed -n 's/^Platforms:[[:space:]]*//p') && "
            "test -n \"$platforms\" && "
            f"{checks}"
        )
        return command, "check Docker buildx platforms", 60

    @staticmethod
    def _git_auth_prefix(token: str) -> str:
        if not token:
            raise ValueError("GitHub App installation token is required")
        basic_auth = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        header = shlex.quote(f"Authorization: Basic {basic_auth}")
        return f"git -c http.https://github.com/.extraheader={header}"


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
