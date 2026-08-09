from __future__ import annotations

import json
import shlex
from datetime import timedelta
from typing import Mapping

from ...shared.utils import utcnow
from ..workflows.domain import (
    ActivityNode,
    CompleteNode,
    FailNode,
    FailureCategory,
    NodeExecutionContext,
    NodeStatus,
    RetryPolicy,
    StartChildWorkflow,
    TERMINAL_NODE_STATUSES,
    WaitNode,
    WorkflowFailure,
    WorkflowGraph,
    WorkflowOutcome,
)
from ..workflows.activities import AgentActivityLauncher
from ..workflows.repository import PostgresWorkflowRepository
from .domain import GitDeliverySource, ImageDeliverySource
from .service import DeliveryBusy, DeliveryService


class DeliveryWorkflowDefinition:
    type = "delivery"
    version = 1

    def build_graph(self, workflow_input: Mapping[str, object]) -> WorkflowGraph:
        rollback = str(workflow_input.get("trigger") or "") == "rollback"
        prefix = (
            (
                ActivityNode(key="resolve_source", handler="delivery.step"),
                ActivityNode(
                    key="inspect_rollback_runtime",
                    handler="delivery.step",
                    dependencies=("resolve_source",),
                    retry_policy=RetryPolicy(max_attempts=3),
                ),
                ActivityNode(
                    key="validate_rollback_runtime",
                    handler="delivery.step",
                    dependencies=("inspect_rollback_runtime",),
                    retry_policy=RetryPolicy(max_attempts=1),
                ),
                ActivityNode(
                    key="acquire_delivery_lease",
                    handler="delivery.step",
                    dependencies=("validate_rollback_runtime",),
                ),
            )
            if rollback
            else (
                ActivityNode(key="acquire_delivery_lease", handler="delivery.step"),
                ActivityNode(
                    key="resolve_source",
                    handler="delivery.step",
                    dependencies=("acquire_delivery_lease",),
                ),
            )
        )
        nodes = (
            *prefix,
            ActivityNode(
                key="resolve_image",
                handler="delivery.step",
                dependencies=(
                    "acquire_delivery_lease" if rollback else "resolve_source",
                ),
                retry_policy=RetryPolicy(max_attempts=3),
            ),
            ActivityNode(
                key="select_targets",
                handler="delivery.step",
                dependencies=("resolve_image",),
            ),
            ActivityNode(
                key="deploy_targets",
                handler="delivery.step",
                dependencies=("select_targets",),
            ),
            ActivityNode(
                key="aggregate_delivery",
                handler="delivery.step",
                dependencies=("deploy_targets",),
            ),
            ActivityNode(
                key="release_delivery_lease",
                handler="delivery.step",
                dependencies=("aggregate_delivery",),
            ),
        )
        return WorkflowGraph(nodes)

    def aggregate(self, workflow_input, node_outputs) -> WorkflowOutcome:
        result = dict(node_outputs.get("aggregate_delivery") or {})
        status = str(result.get("status") or "Succeeded")
        code = {
            "PartiallyFailed": "DELIVERY_PARTIALLY_SUCCEEDED",
            "Superseded": "DELIVERY_SUPERSEDED",
        }.get(status, "DELIVERY_SUCCEEDED")
        return WorkflowOutcome(
            code=code,
            output=result,
            resource_refs={"delivery": str(workflow_input["delivery_run_id"])},
            succeeded=status != "Failed",
        )


class DeliveryWorkflowHandler:
    def __init__(
        self,
        service: DeliveryService,
        workflow_repository: PostgresWorkflowRepository,
        activities: AgentActivityLauncher,
    ) -> None:
        self.service = service
        self.workflow_repository = workflow_repository
        self.activities = activities

    async def execute(self, context: NodeExecutionContext):
        run = self._run(context)
        if context.node_key == "acquire_delivery_lease":
            return self._acquire(context, run)
        if context.node_key == "resolve_source":
            return CompleteNode(
                {
                    "source_kind": run.source_kind,
                    "commit_sha": run.commit_sha,
                    "git_branch": run.git_branch,
                }
            )
        if context.node_key == "inspect_rollback_runtime":
            return self._inspect_rollback_runtime(context, run)
        if context.node_key == "validate_rollback_runtime":
            return self._validate_rollback_runtime(context, run)
        if context.node_key == "resolve_image":
            return self._resolve_image(run)
        if context.node_key == "select_targets":
            return self._select_targets(context, run)
        if context.node_key == "deploy_targets":
            return self._collect_deployments(context, run)
        if context.node_key == "aggregate_delivery":
            return self._aggregate(context, run)
        self.service.repository.release_lease(
            run.service_id, context.workflow_run_id
        )
        return CompleteNode({"released": True})

    def _run(self, context: NodeExecutionContext):
        run_id = str(context.workflow_input.get("delivery_run_id") or "")
        run = self.service.get_run(run_id)
        if run is None:
            raise ValueError("delivery run not found")
        return run

    def _acquire(self, context, run):
        service = (
            self.service._snapshot_codec().restore_service(run.service_config_snapshot)
            if run.service_config_snapshot
            else self.service.image_build_service.service_repository.get_service(run.service_id)
        )
        if service is None:
            raise ValueError("service not found")
        redeploy = run.trigger_payload.get("redeploy")
        build_reused = isinstance(run.source, ImageDeliverySource) or (
            isinstance(redeploy, dict)
            and redeploy.get("image_strategy") == "reuse_existing"
        )
        if not build_reused and self.service.image_build_service.repository.find_active(
            service.build_agent_id, service.id
        ):
            return WaitNode(
                reason="another image build is active",
                resume_at=utcnow() + timedelta(seconds=5),
            )
        if not self.service.repository.try_acquire_lease(
            run.service_id, context.workflow_run_id
        ):
            return WaitNode(
                reason="another delivery is active",
                resume_at=utcnow() + timedelta(seconds=5),
            )
        return CompleteNode({"acquired": True})

    def _inspect_rollback_runtime(self, context: NodeExecutionContext, run):
        _source_record, environment = self._rollback_context(run)
        runtime = self.service.container_runtime_service
        if runtime is None:
            return self._rollback_failure(
                "RUNTIME_SERVICE_UNAVAILABLE",
                "container runtime service is not configured",
                retryable=True,
            )
        if not runtime.agent_online(environment.agent_id):
            return self._rollback_failure(
                "AGENT_OFFLINE",
                "rollback target agent is offline",
                retryable=True,
            )
        container_name = shlex.quote(environment.container_name)
        command = (
            "docker inspect --format '"
            "{{json .State.Running}}{{printf \"\\t\"}}"
            "{{json .Config.Image}}{{printf \"\\t\"}}"
            "{{json (index .Config.Labels \"devops-control-plane.git.commit\")}}"
            "{{printf \"\\t\"}}"
            "{{json (index .Config.Labels \"org.opencontainers.image.revision\")}}' "
            f"{container_name} 2>/dev/null || "
            "printf 'false\\t\"\"\\t\"\"\\t\"\"\\n'"
        )
        return self.activities.start_shell(
            context,
            agent_id=environment.agent_id,
            command=command,
            display_command=f"inspect current container {environment.container_name}",
            timeout_seconds=30,
        )

    def _validate_rollback_runtime(self, context: NodeExecutionContext, run):
        source_record, _environment = self._rollback_context(run)
        output = dict(
            context.dependency_outputs.get("inspect_rollback_runtime") or {}
        )
        raw = str(output.get("stdout") or "").strip()
        try:
            fields = raw.splitlines()[-1].split("\t") if raw else []
            if len(fields) != 4:
                raise ValueError("unexpected field count")
            running, runtime_image, primary_commit, fallback_commit = (
                json.loads(field) for field in fields
            )
        except (IndexError, TypeError, ValueError):
            return self._rollback_failure(
                "INVALID_RUNTIME_INSPECTION",
                "agent returned an invalid container inspection result",
            )
        if not bool(running):
            return self._rollback_failure(
                "CURRENT_DEPLOYMENT_NOT_RUNNING",
                "the current deployment container is not running",
            )
        commit_sha = str(primary_commit or fallback_commit or "")
        runtime_image = str(runtime_image or "")
        current = self.service.repository.find_current_record(
            source_record.run.project_id,
            source_record.run.service_id,
            source_record.target.environment_name,
            runtime_image=runtime_image,
            commit_sha=commit_sha,
        )
        if current is None:
            return self._rollback_failure(
                "CURRENT_DELIVERY_NOT_IDENTIFIED",
                "the current running deployment could not be identified",
            )
        if current.target.id == source_record.target.id:
            return self._rollback_failure(
                "ROLLBACK_TARGET_ALREADY_CURRENT",
                (
                    "this deployment is already running in "
                    f"{source_record.target.environment_name}"
                ),
            )
        trigger_payload = dict(run.trigger_payload)
        rollback = dict(trigger_payload.get("rollback") or {})
        rollback["current_delivery_target_id"] = current.target.id
        trigger_payload["rollback"] = rollback
        run.trigger_payload = trigger_payload
        self.service.repository.save(run)
        return CompleteNode(
            {
                "current_delivery_target_id": current.target.id,
                "runtime_image": runtime_image,
            }
        )

    def _rollback_context(self, run):
        rollback = run.trigger_payload.get("rollback")
        if not isinstance(rollback, dict):
            raise ValueError("rollback metadata is unavailable")
        source_target_id = str(rollback.get("source_delivery_target_id") or "")
        source_record = self.service.repository.get_record(source_target_id)
        if source_record is None:
            raise ValueError("rollback source delivery record not found")
        environment = self.service.service_environment_repository.get_environment(
            run.service_id,
            source_record.target.environment_name,
        )
        if environment is None:
            raise ValueError("service environment does not exist")
        return source_record, environment

    @staticmethod
    def _rollback_failure(code: str, message: str, *, retryable: bool = False):
        return FailNode(
            WorkflowFailure(
                code=code,
                category=(
                    FailureCategory.TRANSIENT
                    if retryable
                    else FailureCategory.PERMANENT
                ),
                message=message,
                retryable=retryable,
            )
        )

    def _resolve_image(self, run):
        if isinstance(run.source, ImageDeliverySource):
            return CompleteNode(
                {
                    "image_tag": run.source.tag,
                    "image": f"{run.source.repository}:{run.source.tag}",
                    "image_digest": run.source.digest,
                    "image_repository_id": run.source.repository_id,
                    "build_reused": True,
                }
            )
        service = (
            self.service._snapshot_codec().restore_service(run.service_config_snapshot)
            if run.service_config_snapshot
            else self.service.image_build_service.service_repository.get_service(run.service_id)
        )
        if service is None:
            raise ValueError("service not found")
        build = (
            self.service.image_build_service.get_build(run.image_build_id)
            if run.image_build_id
            else None
        )
        if build is None:
            options = {"service_override": service} if run.service_config_snapshot else {}
            if isinstance(run.trigger_payload.get("manual"), dict):
                options["trigger_type"] = "ManualDelivery"
            build = self.service.image_build_service.start_auto_build_from_commit(
                run.project_id,
                run.service_id,
                f"refs/heads/{run.git_branch}",
                run.commit_sha,
                run.trigger_payload,
                delivery_run_id=run.id,
                **options,
            )
            run.image_build_id = build.id
            self.service.repository.save(run)
        if build.status == "Succeeded":
            return CompleteNode(
                {
                    "build_id": build.id,
                    "image_tag": build.image_tag,
                    "image": build.resolved_image,
                    "image_digest": build.image_digest,
                    "image_repository_id": build.image_repository_id,
                    "build_reused": False,
                }
            )
        return StartChildWorkflow(
            workflow_type="image-build",
            workflow_input={"build_id": build.id},
            resource_type="image-build",
            resource_id=build.id,
            idempotency_key=f"delivery:{run.id}:image-build",
        )

    def _select_targets(self, context: NodeExecutionContext, run):
        image = dict(context.dependency_outputs.get("resolve_image") or {})
        created = []
        deployment_node_keys = []
        for target in run.targets:
            if target.disposition == "Skipped":
                continue
            if target.environment_config_snapshot:
                environment = self.service._snapshot_codec().restore_environment(
                    target.environment_config_snapshot
                )
            else:
                environment = self.service.service_environment_repository.get_environment(
                    run.service_id, target.environment_name
                )
                if isinstance(run.source, GitDeliverySource) and (
                    environment is None
                    or not environment.branch_tracking.matches(run.git_branch)
                ):
                    target.disposition = "Skipped"
                    target.disposition_reason = "branch tracking no longer matches"
                    continue
            deployment = (
                self.service.deployment_service.get_deployment(target.deployment_id)
                if target.deployment_id
                else None
            )
            if deployment is None:
                snapshot_options = (
                    {
                        "service_config_snapshot": run.service_config_snapshot,
                        "environment_config_snapshot": target.environment_config_snapshot,
                    }
                    if run.service_config_snapshot and target.environment_config_snapshot
                    else {}
                )
                deployment = self.service.deployment_service.start_deployment(
                    run.project_id,
                    run.service_id,
                    target.environment_name,
                    str(image.get("image_tag") or ""),
                    delivery_run_id=run.id,
                    image_digest=str(image.get("image_digest") or ""),
                    image_repository_id=str(image.get("image_repository_id") or ""),
                    resolved_image=str(image.get("image") or ""),
                    **snapshot_options,
                )
                target.deployment_id = deployment.id
            deployment_node_key = f"deploy:{target.id}"
            self.workflow_repository.add_dynamic_node(
                run_id=context.workflow_run_id,
                node_key=deployment_node_key,
                node_kind="Subworkflow",
                handler="delivery.deploy-child",
                dependencies=["select_targets"],
                node_input={
                    "target_id": target.id,
                    "deployment_id": deployment.id,
                    "allow_failure": True,
                },
            )
            deployment_node_keys.append(deployment_node_key)
            created.append(
                {"target_id": target.id, "deployment_id": deployment.id}
            )
        self.workflow_repository.extend_node_dependencies(
            run_id=context.workflow_run_id,
            node_key="deploy_targets",
            dependencies=deployment_node_keys,
        )
        self.service.repository.save(run)
        return CompleteNode({"deployments": created})

    def _collect_deployments(self, context: NodeExecutionContext, run):
        nodes = [
            node
            for node in self.workflow_repository.list_nodes(context.workflow_run_id)
            if node.node_key.startswith("deploy:")
        ]
        if any(node.status not in TERMINAL_NODE_STATUSES for node in nodes):
            return WaitNode(
                reason="waiting for deployment workflows",
                resume_at=utcnow() + timedelta(seconds=1),
            )
        target_by_id = {target.id: target for target in run.targets}
        results = []
        for node in nodes:
            target_id = str(node.input.get("target_id") or "")
            target = target_by_id.get(target_id)
            if target is None:
                continue
            child_status = str(node.output.get("child_status") or "Succeeded")
            results.append(
                {
                    "target_id": target.id,
                    "environment": target.environment_name,
                    "status": child_status,
                    "deployment_id": target.deployment_id,
                    "error_message": str(
                        node.output.get("child_error_message") or ""
                    ),
                }
            )
        skipped = [
            {
                "target_id": target.id,
                "environment": target.environment_name,
                "status": "Skipped",
                "deployment_id": target.deployment_id,
                "error_message": target.disposition_reason,
            }
            for target in run.targets
            if target.disposition == "Skipped"
        ]
        results.extend(skipped)
        return CompleteNode(
            {
                "succeeded": sum(item["status"] == "Succeeded" for item in results),
                "failed": sum(item["status"] != "Succeeded" and item["status"] != "Skipped" for item in results),
                "skipped": sum(item["status"] == "Skipped" for item in results),
                "targets": results,
            }
        )

    def _aggregate(self, context, run):
        collected = dict(context.dependency_outputs.get("deploy_targets") or {})
        succeeded = int(collected.get("succeeded") or 0)
        failed = int(collected.get("failed") or 0)
        skipped = int(collected.get("skipped") or 0)
        if succeeded and not failed and not skipped:
            status = "Succeeded"
        elif skipped and not succeeded and not failed:
            status = "Superseded"
        elif succeeded:
            status = "PartiallyFailed"
        else:
            status = "Failed"
        targets = list(collected.get("targets") or [])
        error_message = "; ".join(
            f"{item.get('environment')}: {item.get('error_message') or item.get('status')}"
            for item in targets
            if item.get("status") != "Succeeded"
        )
        return CompleteNode(
            {
                "delivery_run_id": run.id,
                "status": status,
                "error_message": error_message,
                "targets": targets,
            }
        )


class DeliveryDeployChildHandler:
    async def execute(self, context: NodeExecutionContext):
        deployment_id = str(context.node_input.get("deployment_id") or "")
        return StartChildWorkflow(
            workflow_type="deployment",
            workflow_input={"deployment_id": deployment_id},
            resource_type="deployment",
            resource_id=deployment_id,
            idempotency_key=f"delivery:{context.workflow_run_id}:{context.node_key}",
        )
