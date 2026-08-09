from __future__ import annotations

import base64
import shlex
from typing import Mapping

from .domain import ImageBuild


class ImageBuildCommandFactory:
    """Pure command construction for one ImageBuild workflow activity."""

    @staticmethod
    def workspace(build: ImageBuild) -> tuple[str, str]:
        root = f"$HOME/.devops-control-plane/builds/{build.service_id}"
        return root, f"{root}/repo"

    def prepare_workspace(self, build: ImageBuild) -> tuple[str, str, int]:
        workspace, _ = self.workspace(build)
        return f"mkdir -p {workspace}", "prepare build workspace", 900

    def sync_repository(
        self, build: ImageBuild, token: str
    ) -> tuple[str, str, int]:
        _, repository = self.workspace(build)
        auth = self._git_auth_prefix(token)
        command = (
            f"if [ -d {repository}/.git ]; then cd {repository} && "
            f"{auth} fetch --prune origin; else {auth} clone "
            f"{shlex.quote(build.git_repository)} {repository}; fi"
        )
        return command, "sync GitHub App repository", 900

    def checkout_source(
        self, build: ImageBuild, token: str
    ) -> tuple[str, str, int]:
        _, repository = self.workspace(build)
        if build.commit_sha:
            commit = shlex.quote(build.commit_sha)
            return (
                f"cd {repository} && git checkout --detach {commit}",
                f"checkout commit {build.commit_sha}",
                900,
            )
        branch = shlex.quote(build.git_branch)
        auth = self._git_auth_prefix(token)
        return (
            f"cd {repository} && git checkout {branch} && "
            f"{auth} pull --ff-only origin {branch}",
            f"checkout and update branch {build.git_branch}",
            900,
        )

    def verify_commit(self, build: ImageBuild) -> tuple[str, str, int] | None:
        if not build.commit_sha:
            return None
        _, repository = self.workspace(build)
        commit = shlex.quote(build.commit_sha)
        return (
            f"cd {repository} && test \"$(git rev-parse HEAD)\" = {commit}",
            f"verify commit {build.commit_sha}",
            120,
        )

    def registry_login(
        self, registry_auth: Mapping[str, str] | None
    ) -> tuple[str, str, int] | None:
        if not registry_auth:
            return None
        registry_url = shlex.quote(str(registry_auth.get("registryUrl") or ""))
        username = shlex.quote(str(registry_auth.get("username") or ""))
        password = shlex.quote(str(registry_auth.get("password") or ""))
        command = (
            f"printf %s {password} | docker login {registry_url} "
            f"--username {username} --password-stdin"
        )
        display = (
            f"docker login {str(registry_auth.get('registryUrl') or '')} "
            f"--username {str(registry_auth.get('username') or '')} --password-stdin"
        )
        return command, display, 300

    def build_image(self, build: ImageBuild) -> tuple[str, str, int]:
        _, repository = self.workspace(build)
        labels = (
            f"--label devops-control-plane.git.branch={shlex.quote(build.git_branch)} "
            '--label devops-control-plane.git.commit="$(git rev-parse HEAD)" '
            '--label devops-control-plane.git.commit_info="$(git log -1 --pretty=%s)" '
            '--label org.opencontainers.image.revision="$(git rev-parse HEAD)"'
        )
        if build.multi_platform_build_enabled:
            command = (
                f"cd {repository} && docker buildx build --platform "
                f"{shlex.quote(','.join(build.build_platforms))} -f "
                f"{shlex.quote(build.dockerfile_path)} -t "
                f"{shlex.quote(build.resolved_image)} {labels} --push "
                f"{shlex.quote(build.build_context_dir)}"
            )
        else:
            command = (
                f"cd {repository} && docker build -f "
                f"{shlex.quote(build.dockerfile_path)} -t "
                f"{shlex.quote(build.resolved_image)} {labels} "
                f"{shlex.quote(build.build_context_dir)}"
            )
        return command, "build container image", build.build_timeout_minutes * 60

    def push_image(self, build: ImageBuild) -> tuple[str, str, int] | None:
        if build.multi_platform_build_enabled:
            return None
        return (
            f"docker push {shlex.quote(build.resolved_image)}",
            f"push image {build.resolved_image}",
            900,
        )

    def resolve_digest(self, build: ImageBuild) -> tuple[str, str, int]:
        image = shlex.quote(build.resolved_image)
        command = (
            "digest=$(docker buildx imagetools inspect --format "
            "'{{json .Manifest.Digest}}' " + image + " 2>/dev/null | tr -d '\"'); "
            "if [ -z \"$digest\" ]; then digest=$(docker image inspect --format "
            "'{{index .RepoDigests 0}}' " + image + " | sed 's/^.*@//'); fi; "
            "printf '%s\\n' \"$digest\"; printf '%s' \"$digest\" | "
            "grep -Eq '^sha256:[0-9a-fA-F]{64}$'"
        )
        return command, f"inspect digest for {build.resolved_image}", 300

    @staticmethod
    def _git_auth_prefix(token: str) -> str:
        if not token:
            raise ValueError("GitHub App installation token is required")
        basic_auth = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        header = shlex.quote(f"Authorization: Basic {basic_auth}")
        return f"git -c http.https://github.com/.extraheader={header}"
