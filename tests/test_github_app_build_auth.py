import unittest
import base64
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.infrastructure.github import (
    GitHubAppClient,
    GitHubRepositoryBranch,
    GitHubRepositoryCredential,
)
from app.modules.agents.domain import CommandExecutionResult
from app.modules.image_builds.domain import ImageBuild
from app.modules.image_builds.runner import DockerImageBuildRunner
from app.modules.services.domain import DockerService


class RecordingExecutor:
    supports_display_commands = True

    def __init__(self, *, push_stdout="", buildx_stderr=""):
        self.calls = []
        self.push_stdout = push_stdout
        self.buildx_stderr = buildx_stderr

    async def execute(self, agent_id, command, timeout_seconds=30, display_command=None):
        self.calls.append((command, display_command))
        if "docker buildx build" in command:
            return CommandExecutionResult(0, "", self.buildx_stderr)
        if command.startswith("docker push "):
            return CommandExecutionResult(0, self.push_stdout, "")
        return CommandExecutionResult(0, "", "")


class GitHubAppBuildAuthTests(unittest.IsolatedAsyncioTestCase):
    def test_invalid_private_key_has_actionable_configuration_error(self):
        client = GitHubAppClient("123", "client-secret-like-value")
        with self.assertRaisesRegex(RuntimeError, "not a PEM private key"):
            client._app_jwt()

    def test_escaped_newlines_are_normalized(self):
        client = GitHubAppClient(
            "123",
            "-----BEGIN PRIVATE KEY-----\\nbody\\n-----END PRIVATE KEY-----",
        )
        self.assertIn("\nbody\n", client.private_key)

    def test_repository_branches_are_loaded_through_github_api(self):
        client = GitHubAppClient("123", "unused")
        client.issue_repository_credential = lambda *_args: GitHubRepositoryCredential(
            clone_url="https://github.com/acme/api.git",
            token="installation-token",
            expires_at="",
        )
        requests = []

        def request(method, path, body=None, *, authorization):
            requests.append((method, path, authorization))
            return [
                {"name": "main", "commit": {"sha": "5b71117234567890"}},
                {"name": "release/1.0", "commit": {"sha": "a1b2c3d4e5f67890"}},
            ]

        client._request = request

        branches = client.list_repository_branches(101, 202, "acme/api")

        self.assertEqual(
            branches,
            [
                GitHubRepositoryBranch("main", "5b71117234567890"),
                GitHubRepositoryBranch("release/1.0", "a1b2c3d4e5f67890"),
            ],
        )
        self.assertEqual(
            requests,
            [
                (
                    "GET",
                    "/repos/acme/api/branches?per_page=100&page=1",
                    "Bearer installation-token",
                )
            ],
        )

    def test_repository_credential_is_reused_until_close_to_expiry(self):
        client = GitHubAppClient("123", "unused")
        credential = GitHubRepositoryCredential(
            clone_url="https://github.com/acme/api.git",
            token="cached-token",
            expires_at=(
                datetime.now(timezone.utc) + timedelta(minutes=10)
            ).isoformat(),
        )
        client._credential_cache[(101, 202, "acme/api")] = credential
        client._app_jwt = lambda: self.fail("cached credential should be reused")

        loaded = client.issue_repository_credential(101, 202, "acme/api")

        self.assertIs(loaded, credential)

    async def test_branch_service_does_not_require_an_online_agent(self):
        from app.modules.image_builds.service import ImageBuildService

        service = SimpleNamespace(
            id="service-1",
            project_id="project-1",
            build_enabled=True,
            github_installation_id=101,
            github_repository_id=202,
            github_repository_full_name="acme/api",
        )
        calls = []

        def list_repository_branches(*args):
            calls.append(args)
            return [
                GitHubRepositoryBranch("release/1.0", "a1b2c3d4e5f67890"),
                GitHubRepositoryBranch("main", "5b71117234567890"),
            ]

        image_build_service = ImageBuildService(
            repository=SimpleNamespace(),
            service_repository=SimpleNamespace(get_service=lambda _id: service),
            project_repository=SimpleNamespace(
                get_project=lambda _id: SimpleNamespace(id="project-1")
            ),
            runner=SimpleNamespace(),
            agent_online=lambda _id: False,
            image_registry_service=SimpleNamespace(),
            github_credentials=SimpleNamespace(
                list_repository_branches=list_repository_branches
            ),
        )

        branches = await image_build_service.list_repository_branches(
            "project-1",
            "service-1",
        )

        self.assertEqual(calls, [(101, 202, "acme/api")])
        self.assertEqual([branch.name for branch in branches], ["main", "release/1.0"])

    async def test_installation_token_is_sent_but_not_stored_in_build_steps(self):
        digest = "sha256:" + ("a" * 64)
        executor = RecordingExecutor(push_stdout=f"latest: digest: {digest} size: 1234\n")
        runner = DockerImageBuildRunner(executor)
        build = ImageBuild(
            id="build-1",
            project_id="project-1",
            service_id="service-1",
            agent_id="agent-1",
            git_repository="https://github.com/acme/api.git",
            git_branch="main",
            build_context_dir=".",
            image_tag="latest",
            resolved_image="registry/acme/api:latest",
        )
        service = DockerService(
            id="service-1",
            project_id="project-1",
            name="api",
            image_repository_id="image-repo-1",
        )

        await runner.run(build, service, "secret-installation-token")

        expected_auth = base64.b64encode(b"x-access-token:secret-installation-token").decode()
        self.assertTrue(any(expected_auth in command for command, _ in executor.calls))
        self.assertTrue(
            any("http.https://github.com/.extraheader" in command for command, _ in executor.calls)
        )
        self.assertTrue(all("Authorization: Bearer" not in command for command, _ in executor.calls))
        self.assertTrue(all("secret-installation-token" not in step.command for step in build.steps))
        self.assertTrue(all(expected_auth not in step.command for step in build.steps))
        redacted = [display for _, display in executor.calls if display]
        self.assertTrue(redacted)
        self.assertTrue(all("secret-installation-token" not in display for display in redacted))
        self.assertEqual(build.status, "Succeeded")
        self.assertEqual(build.image_digest, digest)

    async def test_multi_platform_build_captures_manifest_digest_from_buildx_output(self):
        digest = "sha256:" + ("b" * 64)
        executor = RecordingExecutor(
            buildx_stderr=f"exporting manifest\nwriting image {digest}\ndigest: {digest}\n"
        )
        runner = DockerImageBuildRunner(executor)
        build = ImageBuild(
            id="build-1",
            project_id="project-1",
            service_id="service-1",
            agent_id="agent-1",
            git_repository="https://github.com/acme/api.git",
            git_branch="main",
            build_context_dir=".",
            image_tag="latest",
            resolved_image="registry/acme/api:latest",
            multi_platform_build_enabled=True,
            build_platforms=["linux/amd64", "linux/arm64"],
        )
        service = DockerService(
            id="service-1",
            project_id="project-1",
            name="api",
            image_repository_id="image-repo-1",
        )

        await runner.run(build, service, "secret-installation-token")

        self.assertEqual(build.status, "Succeeded")
        self.assertEqual(build.image_digest, digest)
        self.assertEqual(build.steps[-1].name, "Capture image digest")
        self.assertTrue(any("docker buildx build" in command for command, _ in executor.calls))
        self.assertFalse(any(command.startswith("docker push ") for command, _ in executor.calls))

    async def test_build_fails_when_push_output_has_no_manifest_digest(self):
        executor = RecordingExecutor(push_stdout="push complete\n")
        runner = DockerImageBuildRunner(executor)
        build = ImageBuild(
            id="build-1",
            project_id="project-1",
            service_id="service-1",
            agent_id="agent-1",
            git_repository="https://github.com/acme/api.git",
            git_branch="main",
            build_context_dir=".",
            image_tag="latest",
            resolved_image="registry/acme/api:latest",
        )
        service = DockerService(
            id="service-1",
            project_id="project-1",
            name="api",
            image_repository_id="image-repo-1",
        )

        await runner.run(build, service, "secret-installation-token")

        self.assertEqual(build.status, "Failed")
        self.assertEqual(build.image_digest, "")
        self.assertEqual(build.steps[-1].name, "Capture image digest")
        self.assertEqual(build.steps[-1].status, "Failed")
        self.assertIn("without a valid manifest digest", build.steps[-1].stderr)

    async def test_manual_delivery_checks_out_the_resolved_commit(self):
        executor = RecordingExecutor(push_stdout="digest: sha256:" + ("c" * 64))
        runner = DockerImageBuildRunner(executor)
        commit_sha = "a" * 40
        build = ImageBuild(
            id="build-1",
            project_id="project-1",
            service_id="service-1",
            agent_id="agent-1",
            git_repository="https://github.com/acme/api.git",
            git_branch="main",
            build_context_dir=".",
            image_tag="1-aaaaaaa",
            resolved_image="registry/acme/api:1-aaaaaaa",
            commit_sha=commit_sha,
            trigger_type="ManualDelivery",
        )
        service = DockerService(
            id="service-1",
            project_id="project-1",
            name="api",
            image_repository_id="image-repo-1",
        )

        await runner.run(build, service, "secret-installation-token")

        commands = [command for command, _display in executor.calls]
        self.assertTrue(any(f"git checkout --detach {commit_sha}" in command for command in commands))
        self.assertFalse(any("git pull --ff-only" in command for command in commands))

    async def test_webhook_build_checks_out_and_verifies_exact_commit(self):
        executor = RecordingExecutor(push_stdout="digest: sha256:" + ("d" * 64))
        runner = DockerImageBuildRunner(executor)
        commit_sha = "a1b2c3d4e5f6"
        build = ImageBuild(
            id="build-1",
            project_id="project-1",
            service_id="service-1",
            agent_id="agent-1",
            git_repository="https://github.com/acme/api.git",
            git_branch="main",
            build_context_dir=".",
            image_tag="1-a1b2c3d",
            resolved_image="registry/acme/api:1-a1b2c3d",
            commit_sha=commit_sha,
            trigger_type="GithubWebhook",
        )
        service = DockerService(
            id="service-1",
            project_id="project-1",
            name="api",
            image_repository_id="image-repo-1",
        )

        await runner.run(build, service, "secret-installation-token")

        commands = [command for command, _ in executor.calls]
        assert any(f"checkout --detach {commit_sha}" in command for command in commands)
        assert any("git rev-parse HEAD" in command and commit_sha in command for command in commands)
        assert not any("pull --ff-only" in command for command in commands)


if __name__ == "__main__":
    unittest.main()
