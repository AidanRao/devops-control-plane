from __future__ import annotations

import re
from typing import Mapping

from ..workflows.domain import (
    ActivityNode,
    CompleteNode,
    FailNode,
    FailureCategory,
    NodeExecutionContext,
    RetryPolicy,
    SkipNode,
    WorkflowFailure,
    WorkflowGraph,
    WorkflowOutcome,
)
from ..workflows.activities import AgentActivityLauncher
from .activities import ImageBuildCommandFactory
from .prechecks import (
    PRECHECK_ITEM_KEYS,
    BuildPrecheckCommandFactory,
    BuildPrecheckInput,
    validate_precheck_input,
)
from .service import ImageBuildService


class ImageBuildWorkflowDefinition:
    type = "image-build"
    version = 1

    def build_graph(self, workflow_input: Mapping[str, object]) -> WorkflowGraph:
        keys = [
            "validate_input",
            "allocate_build_number",
            "prepare_workspace",
            "sync_repository",
            "checkout_source",
            "verify_commit",
            "registry_login",
            "build_image",
            "push_image",
            "resolve_image_digest",
            "complete",
        ]
        return WorkflowGraph(
            tuple(
                ActivityNode(
                    key=key,
                    handler="image-build.step",
                    dependencies=(() if index == 0 else (keys[index - 1],)),
                    retry_policy=RetryPolicy(max_attempts=3),
                )
                for index, key in enumerate(keys)
            )
        )

    def aggregate(self, workflow_input, node_outputs) -> WorkflowOutcome:
        output = dict(node_outputs.get("complete") or {})
        build_id = str(workflow_input["build_id"])
        return WorkflowOutcome(
            code="IMAGE_BUILD_SUCCEEDED",
            output=output,
            resource_refs={"image_build": build_id},
        )


class ImageBuildWorkflowHandler:
    _DIGEST = re.compile(r"\bsha256:[0-9a-fA-F]{64}\b")

    def __init__(
        self,
        service: ImageBuildService,
        activities: AgentActivityLauncher,
        commands: ImageBuildCommandFactory | None = None,
    ) -> None:
        self.service = service
        self.activities = activities
        self.commands = commands or ImageBuildCommandFactory()

    async def execute(self, context: NodeExecutionContext):
        build_id = str(context.workflow_input.get("build_id") or "")
        build = self.service.get_build(build_id)
        if build is None:
            raise ValueError("image build not found")
        if context.node_key == "validate_input":
            if not build.agent_id or not build.resolved_image:
                raise ValueError("image build execution input is incomplete")
            return CompleteNode({"build_id": build.id, "agent_id": build.agent_id})
        if context.node_key == "allocate_build_number":
            return CompleteNode(
                {"build_number": build.build_number, "image_tag": build.image_tag}
            )
        if context.node_key == "prepare_workspace":
            return self._start_shell(context, build, self.commands.prepare_workspace(build))
        if context.node_key == "sync_repository":
            token = self.service.issue_repository_token(build)
            return self._start_shell(
                context, build, self.commands.sync_repository(build, token)
            )
        if context.node_key == "checkout_source":
            token = self.service.issue_repository_token(build)
            return self._start_shell(
                context, build, self.commands.checkout_source(build, token)
            )
        if context.node_key == "verify_commit":
            command = self.commands.verify_commit(build)
            return SkipNode({"reason": "branch build has no pinned commit"}) if command is None else self._start_shell(context, build, command)
        if context.node_key == "registry_login":
            command = self.commands.registry_login(
                self.service.resolve_registry_auth(build)
            )
            return SkipNode({"reason": "registry does not require authentication"}) if command is None else self._start_shell(context, build, command)
        if context.node_key == "build_image":
            return self._start_shell(context, build, self.commands.build_image(build))
        if context.node_key == "push_image":
            command = self.commands.push_image(build)
            return SkipNode({"reason": "buildx already pushed the image"}) if command is None else self._start_shell(context, build, command)
        if context.node_key == "resolve_image_digest":
            return self._start_shell(
                context,
                build,
                self.commands.resolve_digest(build),
                output_projection={
                    "type": "sha256_digest",
                    "field": "image_digest",
                },
            )
        if context.node_key == "complete":
            inspect_output = context.dependency_outputs.get("resolve_image_digest") or {}
            image_digest = str(inspect_output.get("image_digest") or "").lower()
            if self._DIGEST.fullmatch(image_digest) is None:
                return FailNode(
                    WorkflowFailure(
                        code="IMAGE_DIGEST_MISSING",
                        category=FailureCategory.PERMANENT,
                        message="image inspect completed without a valid digest",
                    )
                )
            build.image_digest = image_digest
            self.service.repository.save_build(build)
            return CompleteNode(
                {
                    "build_id": build.id,
                    "image": build.resolved_image,
                    "image_tag": build.image_tag,
                    "image_digest": build.image_digest,
                    "image_repository_id": build.image_repository_id,
                }
            )
        return CompleteNode({})

    def _start_shell(
        self,
        context,
        build,
        command,
        *,
        output_projection: Mapping[str, str] | None = None,
    ):
        raw, display, timeout = command
        return self.activities.start_shell(
            context,
            agent_id=build.agent_id,
            command=raw,
            display_command=display,
            timeout_seconds=max(1, int(timeout)),
            output_projection=output_projection,
        )


class BuildPrecheckWorkflowDefinition:
    type = "build-precheck"
    version = 1

    def build_graph(self, workflow_input: Mapping[str, object]) -> WorkflowGraph:
        keys = ("validate_input", *PRECHECK_ITEM_KEYS)
        return WorkflowGraph(
            tuple(
                ActivityNode(
                    key=key,
                    handler="build-precheck.step",
                    dependencies=(() if index == 0 else (keys[index - 1],)),
                    retry_policy=RetryPolicy(
                        max_attempts=(2 if key not in {"validate_input", "agent_online"} else 1)
                    ),
                )
                for index, key in enumerate(keys)
            )
        )

    def aggregate(self, workflow_input, node_outputs) -> WorkflowOutcome:
        return WorkflowOutcome(
            code="BUILD_PRECHECK_SUCCEEDED",
            output={"status": "Succeeded"},
        )


class BuildPrecheckWorkflowHandler:
    _GIT_ITEMS = {"git_accessible", "git_ref_exists", "git_checkout"}

    def __init__(
        self,
        activities: AgentActivityLauncher,
        *,
        agent_exists,
        agent_online,
        github_credentials,
        commands: BuildPrecheckCommandFactory | None = None,
    ) -> None:
        self.activities = activities
        self.agent_exists = agent_exists
        self.agent_online = agent_online
        self.github_credentials = github_credentials
        self.commands = commands or BuildPrecheckCommandFactory()

    async def execute(self, context: NodeExecutionContext):
        request = validate_precheck_input(
            BuildPrecheckInput(**dict(context.workflow_input))
        )
        if context.node_key == "validate_input":
            if not self.agent_exists(request.agent_id):
                raise ValueError("agent not found")
            return CompleteNode({})
        if context.node_key == "agent_online":
            if self.agent_online(request.agent_id):
                return CompleteNode({})
            return FailNode(
                WorkflowFailure(
                    code="AGENT_OFFLINE",
                    category=FailureCategory.PERMANENT,
                    message="agent is offline",
                )
            )

        repository = ""
        token = ""
        if context.node_key in self._GIT_ITEMS:
            credential = self.github_credentials.issue_repository_credential(
                request.github_installation_id,
                request.github_repository_id,
                request.github_repository_full_name,
            )
            repository = credential.clone_url
            token = credential.token
        raw, display, timeout = self.commands.command(
            context.node_key,
            request,
            context.workflow_run_id,
            repository=repository,
            token=token,
        )
        return self.activities.start_shell(
            context,
            agent_id=request.agent_id,
            command=raw,
            display_command=display,
            timeout_seconds=timeout,
        )
