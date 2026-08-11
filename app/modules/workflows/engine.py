from __future__ import annotations

import logging
import threading
from typing import Callable

from ...shared.execution_context import (
    current_execution_log_stream_id,
    current_workflow_node_attempt_id,
    current_workflow_run_id,
)
from .domain import (
    CompleteNode,
    FailNode,
    FailureClassifier,
    FailureCategory,
    NodeExecutionContext,
    NodeStatus,
    SkipNode,
    StartChildWorkflow,
    TERMINAL_NODE_STATUSES,
    WaitExternal,
    WaitNode,
)
from .registry import WorkflowRegistry
from .repository import PostgresWorkflowRepository, WorkflowClaimLostError
from .service import WorkflowLauncher
from .unit_of_work import WorkflowUnitOfWork


logger = logging.getLogger(__name__)


class WorkflowEngine:
    def __init__(
        self,
        repository: PostgresWorkflowRepository,
        registry: WorkflowRegistry,
        launcher: WorkflowLauncher,
        failure_classifier: FailureClassifier | None = None,
        external_execution_canceller=None,
        terminal_finalizer: Callable[[object], None] | None = None,
    ) -> None:
        self.repository = repository
        self.registry = registry
        self.launcher = launcher
        self.failure_classifier = failure_classifier or FailureClassifier()
        self.external_execution_canceller = external_execution_canceller
        self.terminal_finalizer = terminal_finalizer

    async def tick(self, run_id: str) -> None:
        run = self.repository.get(run_id)
        if run is None:
            raise KeyError("workflow run not found")
        active_attempt_ids = (
            self.repository.list_active_attempt_ids(run_id)
            if run.cancellation_requested_at is not None
            else []
        )
        claim = self.repository.start_next_node(run_id)
        if active_attempt_ids and self.external_execution_canceller is not None:
            for attempt_id in active_attempt_ids:
                self.external_execution_canceller.cancel_workflow_attempt_commands(
                    attempt_id
                )
        if claim is None:
            self._settle_if_complete(run_id)
            return
        run, node, attempt = claim
        heartbeat = _AttemptLeaseHeartbeat(self.repository, attempt.id)
        heartbeat.start()
        handler = self.registry.handler(node.handler)
        context = NodeExecutionContext(
            workflow_run_id=run.id,
            node_run_id=node.id,
            attempt_id=attempt.id,
            node_key=node.node_key,
            workflow_input=run.input,
            node_input=node.input,
            dependency_outputs=self.repository.dependency_outputs(node),
        )
        run_token = current_workflow_run_id.set(run.id)
        attempt_token = current_workflow_node_attempt_id.set(attempt.id)
        stream_token = current_execution_log_stream_id.set(attempt.log_stream_id)
        try:
            # Handler side effects (business rows / Agent mailbox) and the node
            # decision are one commit. A worker crash can therefore never leave
            # a dispatched external operation behind a still-Running attempt.
            with WorkflowUnitOfWork(self.repository.session_factory):
                decision = await handler.execute(context)
                if isinstance(decision, CompleteNode):
                    self.repository.complete_node(node.id, attempt.id, decision.output)
                elif isinstance(decision, SkipNode):
                    self.repository.skip_node(node.id, attempt.id, decision.output)
                elif isinstance(decision, WaitNode):
                    self.repository.wait_node(
                        node.id,
                        attempt.id,
                        resume_at=decision.resume_at,
                        reason=decision.reason,
                        output=decision.output,
                    )
                elif isinstance(decision, WaitExternal):
                    self.repository.wait_external(
                        node.id,
                        attempt.id,
                        decision.execution_ref,
                        decision.log_stream_id,
                    )
                elif isinstance(decision, StartChildWorkflow):
                    child = self.launcher.start(
                        workflow_type=decision.workflow_type,
                        workflow_input=decision.workflow_input,
                        resource_type=decision.resource_type or decision.workflow_type,
                        resource_id=decision.resource_id or run.resource_id,
                        project_id=run.project_id,
                        requested_by=run.requested_by,
                        idempotency_key=decision.idempotency_key,
                        parent_run_id=run.id,
                        parent_node_run_id=node.id,
                        root_run_id=run.root_run_id or run.id,
                    )
                    self.repository.attach_child(node.id, attempt.id, child.id)
                elif isinstance(decision, FailNode):
                    changed = self.repository.fail_node(
                        node.id,
                        attempt.id,
                        category=decision.failure.category,
                        code=decision.failure.code,
                        message=decision.failure.message,
                        retryable=decision.failure.retryable,
                    )
                    if not changed:
                        raise WorkflowClaimLostError(
                            "workflow node claim was lost before failure commit"
                        )
                else:
                    raise TypeError(f"unsupported node decision: {type(decision)!r}")
        except WorkflowClaimLostError:
            logger.warning(
                "workflow node result discarded after its claim was lost: "
                "run_id=%s node_key=%s attempt_id=%s",
                run.id,
                node.node_key,
                attempt.id,
            )
        except Exception as exc:
            failure = self.failure_classifier.classify(exc)
            if failure.category == FailureCategory.INTERNAL:
                logger.exception(
                    "workflow node failed unexpectedly: run_id=%s node_key=%s",
                    run.id,
                    node.node_key,
                )
            self.repository.fail_node(
                node.id,
                attempt.id,
                category=failure.category,
                code=failure.code,
                message=failure.message,
                retryable=failure.retryable,
            )
        finally:
            heartbeat.stop()
            current_execution_log_stream_id.reset(stream_token)
            current_workflow_node_attempt_id.reset(attempt_token)
            current_workflow_run_id.reset(run_token)

    def _settle_if_complete(self, run_id: str) -> None:
        run = self.repository.get(run_id)
        if run is None:
            return
        if run.finished_at is not None:
            self._finalize_terminal_resource(run)
            return
        if run.cancellation_requested_at is not None or run.status.value == "Cancelling":
            return
        nodes = self.repository.list_nodes(run_id)
        failed = next((node for node in nodes if node.status == NodeStatus.FAILED), None)
        if failed is not None:
            self.repository.fail_run(
                run_id,
                failed.error_code or "WORKFLOW_NODE_FAILED",
                failed.error_message or f"workflow node {failed.node_key} failed",
            )
            terminal = self.repository.get(run_id)
            if terminal is not None:
                self._finalize_terminal_resource(terminal)
            return
        if not nodes or not all(node.status in TERMINAL_NODE_STATUSES for node in nodes):
            return
        definition = self.registry.definition(run.type, run.definition_version)
        outcome = definition.aggregate(
            run.input,
            {node.node_key: node.output for node in nodes},
        )
        output = {
            **dict(outcome.output),
            "resource_refs": dict(outcome.resource_refs),
        }
        if outcome.succeeded:
            self.repository.complete_run(
                run_id,
                output=output,
                outcome_code=outcome.code,
            )
        else:
            self.repository.fail_run(
                run_id,
                outcome.code,
                str(outcome.output.get("error_message") or outcome.code),
                output=output,
            )
        terminal = self.repository.get(run_id)
        if terminal is not None:
            self._finalize_terminal_resource(terminal)

    def _finalize_terminal_resource(self, run) -> None:
        if self.terminal_finalizer is None:
            return
        try:
            self.terminal_finalizer(run)
        except Exception:
            logger.exception(
                "workflow terminal resource cleanup failed: run_id=%s",
                run.id,
            )


class _AttemptLeaseHeartbeat:
    def __init__(
        self,
        repository: PostgresWorkflowRepository,
        attempt_id: str,
    ) -> None:
        self.repository = repository
        self.attempt_id = attempt_id
        self.interval_seconds = max(1.0, repository.attempt_lease_seconds / 3)
        self._stopping = threading.Event()
        self._thread = threading.Thread(
            target=self._run,
            name=f"workflow-heartbeat-{attempt_id}",
            daemon=True,
        )

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stopping.set()
        self._thread.join(timeout=1.0)

    def _run(self) -> None:
        while not self._stopping.wait(self.interval_seconds):
            try:
                if not self.repository.renew_attempt_lease(self.attempt_id):
                    return
            except Exception:
                logger.exception(
                    "failed to renew workflow attempt lease: attempt_id=%s",
                    self.attempt_id,
                )
