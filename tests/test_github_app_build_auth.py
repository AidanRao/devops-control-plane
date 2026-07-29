import unittest
import base64

from app.infrastructure.github import GitHubAppClient
from app.modules.agents.domain import CommandExecutionResult
from app.modules.image_builds.domain import ImageBuild
from app.modules.image_builds.runner import DockerImageBuildRunner
from app.modules.services.domain import DockerService


class RecordingExecutor:
    supports_display_commands = True

    def __init__(self):
        self.calls = []

    async def execute(self, agent_id, command, timeout_seconds=30, display_command=None):
        self.calls.append((command, display_command))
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

    async def test_installation_token_is_sent_but_not_stored_in_build_steps(self):
        executor = RecordingExecutor()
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

    async def test_webhook_build_checks_out_and_verifies_exact_commit(self):
        executor = RecordingExecutor()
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
