import unittest
import base64
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.infrastructure.github import (
    GitHubAppClient,
    GitHubRepositoryBranch,
    GitHubRepositoryCredential,
)
from app.modules.image_builds.domain import ImageBuild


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

    def test_command_factory_keeps_credentials_out_of_display_commands(self):
        from app.modules.image_builds.activities import ImageBuildCommandFactory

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
        command, display, _ = ImageBuildCommandFactory().sync_repository(
            build, "secret-installation-token"
        )

        expected_auth = base64.b64encode(
            b"x-access-token:secret-installation-token"
        ).decode()
        self.assertIn(expected_auth, command)
        self.assertNotIn("secret-installation-token", display)
        self.assertNotIn(expected_auth, display)

    def test_multi_platform_build_pushes_in_build_activity(self):
        from app.modules.image_builds.activities import ImageBuildCommandFactory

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
        factory = ImageBuildCommandFactory()

        command, _, _ = factory.build_image(build)

        self.assertIn("docker buildx build", command)
        self.assertIn("--push", command)
        self.assertIsNone(factory.push_image(build))

    def test_pinned_commit_has_separate_checkout_and_verification(self):
        from app.modules.image_builds.activities import ImageBuildCommandFactory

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
        factory = ImageBuildCommandFactory()

        checkout, _, _ = factory.checkout_source(build, "token")
        verify, _, _ = factory.verify_commit(build)

        self.assertIn(f"checkout --detach {commit_sha}", checkout)
        self.assertNotIn("pull --ff-only", checkout)
        self.assertIn("git rev-parse HEAD", verify)
        self.assertIn(commit_sha, verify)

if __name__ == "__main__":
    unittest.main()
