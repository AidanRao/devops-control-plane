from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any, Mapping

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError

from ...shared.utils import utcnow
from ...shared.transaction_context import read_session_scope, transaction_scope
from .domain import (
    AttemptStatus,
    FailureCategory,
    NodeStatus,
    RetryPolicy,
    TERMINAL_NODE_STATUSES,
    TERMINAL_WORKFLOW_STATUSES,
    WorkflowGraph,
    WorkflowNodeAttempt,
    WorkflowNodeRun,
    WorkflowRun,
    WorkflowStatus,
)
from .models import (
    execution_log_events,
    execution_log_streams,
    workflow_dispatch_outbox,
    workflow_node_attempts,
    workflow_node_runs,
    workflow_runs,
)
from .state_machine import ensure_node_transition, ensure_workflow_transition


class WorkflowConflictError(RuntimeError):
    pass


class WorkflowClaimLostError(WorkflowConflictError):
    pass


class PostgresWorkflowRepository:
    def __init__(
        self,
        session_factory,
        *,
        log_max_chars: int = 512 * 1024,
        attempt_lease_seconds: int = 60,
    ) -> None:
        self.session_factory = session_factory
        self.log_max_chars = max(0, log_max_chars)
        self.attempt_lease_seconds = max(15, attempt_lease_seconds)

    def create_run(
        self,
        *,
        workflow_type: str,
        definition_version: int,
        workflow_input: Mapping[str, Any],
        graph: WorkflowGraph,
        resource_type: str,
        resource_id: str,
        project_id: str | None = None,
        requested_by: str = "system",
        idempotency_key: str | None = None,
        parent_run_id: str | None = None,
        parent_node_run_id: str | None = None,
        retry_of_run_id: str | None = None,
        root_run_id: str | None = None,
    ) -> WorkflowRun:
        if idempotency_key:
            existing = self.get_by_idempotency_key(idempotency_key)
            if existing is not None:
                return existing
        now = utcnow()
        run_id = str(uuid.uuid4())
        resolved_root = root_run_id or run_id
        run = WorkflowRun(
            id=run_id,
            type=workflow_type,
            definition_version=definition_version,
            status=WorkflowStatus.QUEUED,
            input=dict(workflow_input),
            output={},
            resource_type=resource_type,
            resource_id=resource_id,
            project_id=project_id,
            requested_by=requested_by,
            idempotency_key=idempotency_key,
            root_run_id=resolved_root,
            parent_run_id=parent_run_id,
            parent_node_run_id=parent_node_run_id,
            retry_of_run_id=retry_of_run_id,
            available_at=now,
            created_at=now,
            updated_at=now,
        )
        try:
            with transaction_scope(self.session_factory) as session:
                # A uniqueness race must roll back only this submission, not an
                # enclosing business-resource UoW that still needs to read the
                # winner by idempotency key.
                with session.begin_nested():
                    session.execute(workflow_runs.insert().values(**self._run_values(run)))
                    for node in graph.nodes:
                        session.execute(
                            workflow_node_runs.insert().values(
                                id=str(uuid.uuid4()),
                                workflow_run_id=run_id,
                                node_key=node.key,
                                node_kind=node.kind,
                                handler=node.handler,
                                status=(
                                    NodeStatus.BLOCKED.value
                                    if node.dependencies
                                    else NodeStatus.READY.value
                                ),
                                input=dict(node.input),
                                output={},
                                dependencies=list(node.dependencies),
                                retry_policy={
                                    "max_attempts": node.retry_policy.max_attempts,
                                    "initial_delay_seconds": node.retry_policy.initial_delay_seconds,
                                    "max_delay_seconds": node.retry_policy.max_delay_seconds,
                                    "multiplier": node.retry_policy.multiplier,
                                },
                                current_attempt=0,
                            )
                        )
                    self._enqueue_wakeup(session, run_id, now)
        except IntegrityError as exc:
            if idempotency_key:
                existing = self.get_by_idempotency_key(idempotency_key)
                if existing is not None:
                    return existing
            raise WorkflowConflictError("workflow run already exists") from exc
        return run

    def get(self, run_id: str) -> WorkflowRun | None:
        with read_session_scope(self.session_factory) as session:
            row = session.execute(
                select(workflow_runs).where(workflow_runs.c.id == run_id)
            ).mappings().one_or_none()
            return self._run_from_row(row) if row else None

    def get_by_idempotency_key(self, key: str) -> WorkflowRun | None:
        with read_session_scope(self.session_factory) as session:
            row = session.execute(
                select(workflow_runs).where(workflow_runs.c.idempotency_key == key)
            ).mappings().one_or_none()
            return self._run_from_row(row) if row else None

    def get_for_resource(self, resource_type: str, resource_id: str) -> WorkflowRun | None:
        with read_session_scope(self.session_factory) as session:
            row = session.execute(
                select(workflow_runs)
                .where(workflow_runs.c.resource_type == resource_type)
                .where(workflow_runs.c.resource_id == resource_id)
                .order_by(workflow_runs.c.created_at.desc())
                .limit(1)
            ).mappings().one_or_none()
            return self._run_from_row(row) if row else None

    def get_backlog(self) -> dict[str, Any]:
        active = [
            WorkflowStatus.QUEUED.value,
            WorkflowStatus.RUNNING.value,
            WorkflowStatus.WAITING.value,
            WorkflowStatus.CANCELLING.value,
        ]
        with read_session_scope(self.session_factory) as session:
            rows = session.execute(
                select(
                    workflow_runs.c.type,
                    workflow_runs.c.status,
                    func.count().label("count"),
                )
                .where(workflow_runs.c.status.in_(active))
                .group_by(workflow_runs.c.type, workflow_runs.c.status)
            ).mappings().all()
            oldest_queued_at = session.scalar(
                select(func.min(workflow_runs.c.created_at)).where(
                    workflow_runs.c.status == WorkflowStatus.QUEUED.value
                )
            )
        by_type: dict[str, dict[str, int]] = {}
        totals = {status: 0 for status in active}
        for row in rows:
            status = str(row["status"])
            count = int(row["count"])
            totals[status] += count
            by_type.setdefault(str(row["type"]), {})[status] = count
        return {
            "queued": totals[WorkflowStatus.QUEUED.value],
            "running": totals[WorkflowStatus.RUNNING.value],
            "waiting": totals[WorkflowStatus.WAITING.value],
            "cancelling": totals[WorkflowStatus.CANCELLING.value],
            "oldest_queued_at": oldest_queued_at,
            "by_type": by_type,
        }

    def list_nodes(self, run_id: str) -> list[WorkflowNodeRun]:
        with read_session_scope(self.session_factory) as session:
            rows = session.execute(
                select(workflow_node_runs)
                .where(workflow_node_runs.c.workflow_run_id == run_id)
                .order_by(workflow_node_runs.c.node_key)
            ).mappings().all()
            return [self._node_from_row(row) for row in rows]

    def add_dynamic_node(
        self,
        *,
        run_id: str,
        node_key: str,
        node_kind: str,
        handler: str,
        dependencies: list[str],
        node_input: Mapping[str, Any],
        retry_policy: RetryPolicy | None = None,
    ) -> WorkflowNodeRun:
        policy = retry_policy or RetryPolicy()
        with transaction_scope(self.session_factory) as session:
            existing = session.execute(
                select(workflow_node_runs)
                .where(workflow_node_runs.c.workflow_run_id == run_id)
                .where(workflow_node_runs.c.node_key == node_key)
            ).mappings().one_or_none()
            if existing is None:
                node_id = str(uuid.uuid4())
                session.execute(
                    workflow_node_runs.insert().values(
                        id=node_id,
                        workflow_run_id=run_id,
                        node_key=node_key,
                        node_kind=node_kind,
                        handler=handler,
                        status=NodeStatus.BLOCKED.value if dependencies else NodeStatus.READY.value,
                        input=dict(node_input),
                        output={},
                        dependencies=list(dependencies),
                        retry_policy={
                            "max_attempts": policy.max_attempts,
                            "initial_delay_seconds": policy.initial_delay_seconds,
                            "max_delay_seconds": policy.max_delay_seconds,
                            "multiplier": policy.multiplier,
                        },
                        current_attempt=0,
                    )
                )
            else:
                node_id = str(existing["id"])
        node = self.get_node(node_id)
        assert node is not None
        return node

    def extend_node_dependencies(
        self,
        *,
        run_id: str,
        node_key: str,
        dependencies: list[str],
    ) -> None:
        if not dependencies:
            return
        with transaction_scope(self.session_factory) as session:
            row = session.execute(
                select(workflow_node_runs)
                .where(workflow_node_runs.c.workflow_run_id == run_id)
                .where(workflow_node_runs.c.node_key == node_key)
                .with_for_update()
            ).mappings().one_or_none()
            if row is None:
                raise KeyError("workflow node run not found")
            merged = list(dict.fromkeys([*list(row["dependencies"] or []), *dependencies]))
            session.execute(
                update(workflow_node_runs)
                .where(workflow_node_runs.c.id == row["id"])
                .values(dependencies=merged)
            )

    def list_attempts(self, node_run_id: str) -> list[WorkflowNodeAttempt]:
        with read_session_scope(self.session_factory) as session:
            rows = session.execute(
                select(workflow_node_attempts)
                .where(workflow_node_attempts.c.node_run_id == node_run_id)
                .order_by(workflow_node_attempts.c.attempt)
            ).mappings().all()
            return [self._attempt_from_row(row) for row in rows]

    def list_active_attempt_ids(self, run_id: str) -> list[str]:
        with read_session_scope(self.session_factory) as session:
            return [
                str(value)
                for value in session.execute(
                    select(workflow_node_attempts.c.id)
                    .where(
                        workflow_node_attempts.c.node_run_id.in_(
                            select(workflow_node_runs.c.id).where(
                                workflow_node_runs.c.workflow_run_id == run_id
                            )
                        )
                    )
                    .where(
                        workflow_node_attempts.c.status.in_(
                            [
                                AttemptStatus.RUNNING.value,
                                AttemptStatus.WAITING_EXTERNAL.value,
                            ]
                        )
                    )
                ).scalars().all()
            ]

    def start_next_node(
        self, run_id: str
    ) -> tuple[WorkflowRun, WorkflowNodeRun, WorkflowNodeAttempt] | None:
        now = utcnow()
        with transaction_scope(self.session_factory) as session:
            run_row = session.execute(
                select(workflow_runs)
                .where(workflow_runs.c.id == run_id)
                .with_for_update()
            ).mappings().one_or_none()
            if run_row is None:
                raise KeyError("workflow run not found")
            run = self._run_from_row(run_row)
            if run.status in TERMINAL_WORKFLOW_STATUSES:
                return None
            if run.cancellation_requested_at is not None:
                self._cancel_run(session, run_id, now)
                return None
            if run.status in {WorkflowStatus.QUEUED, WorkflowStatus.WAITING}:
                ensure_workflow_transition(run.status, WorkflowStatus.RUNNING)
                session.execute(
                    update(workflow_runs)
                    .where(workflow_runs.c.id == run_id)
                    .values(
                        status=WorkflowStatus.RUNNING.value,
                        started_at=run.started_at or now,
                        available_at=None,
                        updated_at=now,
                        lock_version=workflow_runs.c.lock_version + 1,
                    )
                )

            self._refresh_waiting_children(session, run_id, now)
            ensure_node_transition(
                NodeStatus.WAITING_RETRY, NodeStatus.READY
            )
            session.execute(
                update(workflow_node_runs)
                .where(workflow_node_runs.c.workflow_run_id == run_id)
                .where(workflow_node_runs.c.status == NodeStatus.WAITING_RETRY.value)
                .where(workflow_node_runs.c.available_at <= now)
                .values(status=NodeStatus.READY.value, available_at=None)
            )
            self._release_blocked_nodes(session, run_id)
            node_row = session.execute(
                select(workflow_node_runs)
                .where(workflow_node_runs.c.workflow_run_id == run_id)
                .where(workflow_node_runs.c.status == NodeStatus.READY.value)
                .order_by(workflow_node_runs.c.node_key)
                .limit(1)
                .with_for_update(skip_locked=True)
            ).mappings().one_or_none()
            if node_row is None:
                return None
            ensure_node_transition(
                NodeStatus(node_row["status"]), NodeStatus.RUNNING
            )
            attempt_number = int(node_row["current_attempt"] or 0) + 1
            attempt_id = str(uuid.uuid4())
            stream_id = str(uuid.uuid4())
            session.execute(
                execution_log_streams.insert().values(
                    id=stream_id,
                    status="Open",
                    retained_chars=0,
                    truncated_before_cursor=None,
                    latest_cursor=-1,
                    created_at=now,
                    updated_at=now,
                    finished_at=None,
                )
            )
            session.execute(
                workflow_node_attempts.insert().values(
                    id=attempt_id,
                    node_run_id=node_row["id"],
                    attempt=attempt_number,
                    status=AttemptStatus.RUNNING.value,
                    failure_category=None,
                    error_code=None,
                    error_message=None,
                    retryable=False,
                    execution_ref=None,
                    log_stream_id=stream_id,
                    next_retry_at=None,
                    lease_expires_at=now
                    + timedelta(seconds=self.attempt_lease_seconds),
                    heartbeat_at=now,
                    started_at=now,
                    finished_at=None,
                )
            )
            session.execute(
                update(workflow_node_runs)
                .where(workflow_node_runs.c.id == node_row["id"])
                .where(workflow_node_runs.c.status == NodeStatus.READY.value)
                .values(
                    status=NodeStatus.RUNNING.value,
                    current_attempt=attempt_number,
                    started_at=node_row["started_at"] or now,
                    error_code=None,
                    error_message=None,
                )
            )
            has_more_ready = session.scalar(
                select(func.count())
                .select_from(workflow_node_runs)
                .where(workflow_node_runs.c.workflow_run_id == run_id)
                .where(workflow_node_runs.c.status == NodeStatus.READY.value)
                .where(workflow_node_runs.c.id != node_row["id"])
            )
            if has_more_ready:
                self._enqueue_wakeup(session, run_id, now)
        refreshed = self.get(run_id)
        node = self.get_node(str(node_row["id"]))
        attempt = self.get_attempt(attempt_id)
        assert refreshed is not None and node is not None and attempt is not None
        return refreshed, node, attempt

    def renew_attempt_lease(self, attempt_id: str) -> bool:
        now = utcnow()
        with transaction_scope(self.session_factory) as session:
            changed = session.execute(
                update(workflow_node_attempts)
                .where(workflow_node_attempts.c.id == attempt_id)
                .where(
                    workflow_node_attempts.c.status == AttemptStatus.RUNNING.value
                )
                .values(
                    heartbeat_at=now,
                    lease_expires_at=now
                    + timedelta(seconds=self.attempt_lease_seconds),
                )
            )
            return changed.rowcount == 1

    def expire_stale_attempts(self, limit: int = 50) -> int:
        now = utcnow()
        expired = 0
        with transaction_scope(self.session_factory) as session:
            rows = session.execute(
                select(
                    workflow_node_attempts.c.id,
                    workflow_node_attempts.c.node_run_id,
                )
                .join(
                    workflow_node_runs,
                    workflow_node_attempts.c.node_run_id
                    == workflow_node_runs.c.id,
                )
                .join(
                    workflow_runs,
                    workflow_node_runs.c.workflow_run_id == workflow_runs.c.id,
                )
                .where(
                    workflow_node_attempts.c.status
                    == AttemptStatus.RUNNING.value
                )
                .where(workflow_node_attempts.c.lease_expires_at <= now)
                .where(workflow_runs.c.cancellation_requested_at.is_(None))
                .order_by(workflow_node_attempts.c.lease_expires_at)
                .limit(limit)
            ).mappings().all()
            for row in rows:
                if self.fail_node(
                    str(row["node_run_id"]),
                    str(row["id"]),
                    category=FailureCategory.TIMED_OUT,
                    code="WORKFLOW_ATTEMPT_LEASE_EXPIRED",
                    message="workflow worker stopped renewing the attempt lease",
                    retryable=True,
                    attempt_status=AttemptStatus.TIMED_OUT,
                    only_if_lease_expired_at=now,
                ):
                    expired += 1
        return expired

    def get_node(self, node_run_id: str) -> WorkflowNodeRun | None:
        with read_session_scope(self.session_factory) as session:
            row = session.execute(
                select(workflow_node_runs).where(workflow_node_runs.c.id == node_run_id)
            ).mappings().one_or_none()
            return self._node_from_row(row) if row else None

    def get_attempt(self, attempt_id: str) -> WorkflowNodeAttempt | None:
        with read_session_scope(self.session_factory) as session:
            row = session.execute(
                select(workflow_node_attempts).where(workflow_node_attempts.c.id == attempt_id)
            ).mappings().one_or_none()
            return self._attempt_from_row(row) if row else None

    def dependency_outputs(self, node: WorkflowNodeRun) -> dict[str, dict[str, Any]]:
        if not node.dependencies:
            return {}
        with read_session_scope(self.session_factory) as session:
            rows = session.execute(
                select(workflow_node_runs.c.node_key, workflow_node_runs.c.output)
                .where(workflow_node_runs.c.workflow_run_id == node.workflow_run_id)
                .where(workflow_node_runs.c.node_key.in_(node.dependencies))
            ).mappings().all()
            return {str(row["node_key"]): dict(row["output"] or {}) for row in rows}

    def complete_node(self, node_run_id: str, attempt_id: str, output: Mapping[str, Any]) -> None:
        self._finish_node(node_run_id, attempt_id, NodeStatus.SUCCEEDED, dict(output))

    def skip_node(self, node_run_id: str, attempt_id: str, output: Mapping[str, Any]) -> None:
        self._finish_node(node_run_id, attempt_id, NodeStatus.SKIPPED, dict(output))

    def wait_node(
        self,
        node_run_id: str,
        attempt_id: str,
        *,
        resume_at: datetime,
        reason: str,
        output: Mapping[str, Any] | None = None,
    ) -> None:
        now = utcnow()
        with transaction_scope(self.session_factory) as session:
            run_id = session.scalar(
                select(workflow_node_runs.c.workflow_run_id).where(
                    workflow_node_runs.c.id == node_run_id
                )
            )
            if run_id is None:
                raise KeyError("workflow node run not found")
            run = session.execute(
                select(workflow_runs)
                .where(workflow_runs.c.id == run_id)
                .with_for_update()
            ).mappings().one()
            if run["cancellation_requested_at"] is not None:
                raise WorkflowClaimLostError("workflow cancellation was requested")
            node = session.execute(
                select(workflow_node_runs)
                .where(workflow_node_runs.c.id == node_run_id)
                .with_for_update()
            ).mappings().one_or_none()
            if node is None or node["status"] != NodeStatus.RUNNING.value:
                raise WorkflowClaimLostError("workflow node claim was lost")
            attempt = session.execute(
                select(workflow_node_attempts)
                .where(workflow_node_attempts.c.id == attempt_id)
                .with_for_update()
            ).mappings().one_or_none()
            if attempt is None or attempt["status"] != AttemptStatus.RUNNING.value:
                raise WorkflowClaimLostError("workflow attempt lease was lost")
            ensure_node_transition(
                NodeStatus(node["status"]), NodeStatus.WAITING_RETRY
            )
            ensure_workflow_transition(
                WorkflowStatus(run["status"]), WorkflowStatus.WAITING
            )
            stream_id = session.scalar(
                select(workflow_node_attempts.c.log_stream_id).where(
                    workflow_node_attempts.c.id == attempt_id
                )
            )
            session.execute(
                delete(workflow_node_attempts).where(
                    workflow_node_attempts.c.id == attempt_id
                )
            )
            if stream_id:
                session.execute(
                    delete(execution_log_streams).where(
                        execution_log_streams.c.id == stream_id
                    )
                )
            session.execute(
                update(workflow_node_runs)
                .where(workflow_node_runs.c.id == node_run_id)
                .where(workflow_node_runs.c.status == NodeStatus.RUNNING.value)
                .values(
                    status=NodeStatus.WAITING_RETRY.value,
                    output=dict(output or {}),
                    error_code="WAITING_RESOURCE",
                    error_message=reason,
                    available_at=resume_at,
                    current_attempt=workflow_node_runs.c.current_attempt - 1,
                )
            )
            session.execute(
                update(workflow_runs)
                .where(workflow_runs.c.id == run_id)
                .values(status=WorkflowStatus.WAITING.value, available_at=resume_at, updated_at=now)
            )
            self._enqueue_wakeup(session, str(run_id), resume_at)

    def wait_external(
        self,
        node_run_id: str,
        attempt_id: str,
        execution_ref: str,
        log_stream_id: str | None = None,
    ) -> None:
        with transaction_scope(self.session_factory) as session:
            node = session.execute(
                select(workflow_node_runs)
                .where(workflow_node_runs.c.id == node_run_id)
                .with_for_update()
            ).mappings().one_or_none()
            attempt = session.execute(
                select(workflow_node_attempts)
                .where(workflow_node_attempts.c.id == attempt_id)
                .with_for_update()
            ).mappings().one_or_none()
            if (
                node is None
                or node["status"] != NodeStatus.RUNNING.value
                or attempt is None
                or attempt["status"] != AttemptStatus.RUNNING.value
            ):
                raise WorkflowClaimLostError("workflow node claim was lost")
            ensure_node_transition(
                NodeStatus(node["status"]), NodeStatus.WAITING_EXTERNAL
            )
            values: dict[str, Any] = {
                "status": AttemptStatus.WAITING_EXTERNAL.value,
                "execution_ref": execution_ref,
            }
            if log_stream_id:
                values["log_stream_id"] = log_stream_id
            attempt_changed = session.execute(
                update(workflow_node_attempts)
                .where(workflow_node_attempts.c.id == attempt_id)
                .where(workflow_node_attempts.c.status == AttemptStatus.RUNNING.value)
                .values(**values, lease_expires_at=None)
            )
            node_changed = session.execute(
                update(workflow_node_runs)
                .where(workflow_node_runs.c.id == node_run_id)
                .where(workflow_node_runs.c.status == NodeStatus.RUNNING.value)
                .values(status=NodeStatus.WAITING_EXTERNAL.value)
            )
            if attempt_changed.rowcount != 1 or node_changed.rowcount != 1:
                raise WorkflowClaimLostError("workflow node claim was lost")

    def attach_child(self, node_run_id: str, attempt_id: str, child_run_id: str) -> None:
        now = utcnow()
        with transaction_scope(self.session_factory) as session:
            parent_run_id = session.scalar(
                select(workflow_node_runs.c.workflow_run_id).where(
                    workflow_node_runs.c.id == node_run_id
                )
            )
            if parent_run_id is None:
                raise KeyError("workflow node run not found")
            parent_run = session.execute(
                select(workflow_runs)
                .where(workflow_runs.c.id == parent_run_id)
                .with_for_update()
            ).mappings().one()
            if parent_run["cancellation_requested_at"] is not None:
                raise WorkflowClaimLostError("workflow cancellation was requested")
            node = session.execute(
                select(workflow_node_runs)
                .where(workflow_node_runs.c.id == node_run_id)
                .with_for_update()
            ).mappings().one_or_none()
            attempt = session.execute(
                select(workflow_node_attempts)
                .where(workflow_node_attempts.c.id == attempt_id)
                .with_for_update()
            ).mappings().one_or_none()
            if (
                node is None
                or node["status"] != NodeStatus.RUNNING.value
                or attempt is None
                or attempt["status"] != AttemptStatus.RUNNING.value
            ):
                raise WorkflowClaimLostError("workflow node claim was lost")
            ensure_node_transition(
                NodeStatus(node["status"]), NodeStatus.WAITING_CHILD
            )
            attempt_changed = session.execute(
                update(workflow_node_attempts)
                .where(workflow_node_attempts.c.id == attempt_id)
                .where(workflow_node_attempts.c.status == AttemptStatus.RUNNING.value)
                .values(
                    status=AttemptStatus.WAITING_EXTERNAL.value,
                    execution_ref=child_run_id,
                    lease_expires_at=None,
                )
            )
            node_changed = session.execute(
                update(workflow_node_runs)
                .where(workflow_node_runs.c.id == node_run_id)
                .where(workflow_node_runs.c.status == NodeStatus.RUNNING.value)
                .values(status=NodeStatus.WAITING_CHILD.value, child_workflow_run_id=child_run_id)
            )
            if attempt_changed.rowcount != 1 or node_changed.rowcount != 1:
                raise WorkflowClaimLostError("workflow node claim was lost")
            if parent_run_id:
                current_status = WorkflowStatus(parent_run["status"])
                if current_status == WorkflowStatus.RUNNING:
                    ensure_workflow_transition(
                        current_status, WorkflowStatus.WAITING
                    )
                    session.execute(
                        update(workflow_runs)
                        .where(workflow_runs.c.id == parent_run_id)
                        .values(status=WorkflowStatus.WAITING.value, updated_at=now)
                    )

    def fail_node(
        self,
        node_run_id: str,
        attempt_id: str,
        *,
        category: FailureCategory,
        code: str,
        message: str,
        retryable: bool,
        attempt_status: AttemptStatus = AttemptStatus.FAILED,
        only_if_lease_expired_at: datetime | None = None,
    ) -> bool:
        now = utcnow()
        with transaction_scope(self.session_factory) as session:
            workflow_run_id = session.scalar(
                select(workflow_node_runs.c.workflow_run_id).where(
                    workflow_node_runs.c.id == node_run_id
                )
            )
            if workflow_run_id is None:
                return False
            run = session.execute(
                select(workflow_runs)
                .where(workflow_runs.c.id == workflow_run_id)
                .with_for_update()
            ).mappings().one_or_none()
            if run is None or run["cancellation_requested_at"] is not None:
                return False
            node = session.execute(
                select(workflow_node_runs)
                .where(workflow_node_runs.c.id == node_run_id)
                .with_for_update()
            ).mappings().one_or_none()
            if node is None or node["status"] not in {
                NodeStatus.RUNNING.value,
                NodeStatus.WAITING_EXTERNAL.value,
            }:
                return False
            attempt = session.execute(
                select(workflow_node_attempts)
                .where(workflow_node_attempts.c.id == attempt_id)
                .with_for_update()
            ).mappings().one_or_none()
            if attempt is None or attempt["status"] not in {
                AttemptStatus.RUNNING.value,
                AttemptStatus.WAITING_EXTERNAL.value,
            }:
                return False
            if only_if_lease_expired_at is not None:
                still_expired = session.scalar(
                    select(workflow_node_attempts.c.id)
                    .where(workflow_node_attempts.c.id == attempt_id)
                    .where(
                        workflow_node_attempts.c.lease_expires_at
                        <= only_if_lease_expired_at
                    )
                )
                if still_expired is None:
                    return False
            policy = RetryPolicy(**dict(node["retry_policy"] or {}))
            can_retry = retryable and int(node["current_attempt"]) < policy.max_attempts
            target_node_status = (
                NodeStatus.WAITING_RETRY if can_retry else NodeStatus.FAILED
            )
            ensure_node_transition(NodeStatus(node["status"]), target_node_status)
            next_retry_at = policy.delay_for(int(node["current_attempt"])) + now if can_retry else None
            session.execute(
                update(workflow_node_attempts)
                .where(workflow_node_attempts.c.id == attempt_id)
                .values(
                    status=attempt_status.value,
                    failure_category=category.value,
                    error_code=code,
                    error_message=message,
                    retryable=retryable,
                    next_retry_at=next_retry_at,
                    lease_expires_at=None,
                    finished_at=now,
                )
            )
            session.execute(
                update(workflow_node_runs)
                .where(workflow_node_runs.c.id == node_run_id)
                .values(
                    status=target_node_status.value,
                    error_code=code,
                    error_message=message,
                    available_at=next_retry_at,
                    finished_at=None if can_retry else now,
                )
            )
            self._close_attempt_stream(session, attempt_id, now)
            if can_retry:
                session.execute(
                    update(workflow_runs)
                    .where(workflow_runs.c.id == node["workflow_run_id"])
                    .values(status=WorkflowStatus.WAITING.value, available_at=next_retry_at, updated_at=now)
                )
                self._enqueue_wakeup(session, str(node["workflow_run_id"]), next_retry_at)
            else:
                # A terminal node failure still needs one final engine tick to
                # settle the owning workflow and skip its blocked descendants.
                self._enqueue_wakeup(session, str(node["workflow_run_id"]), now)
            return True

    def complete_run(
        self,
        run_id: str,
        *,
        output: Mapping[str, Any],
        outcome_code: str,
    ) -> WorkflowRun:
        now = utcnow()
        with transaction_scope(self.session_factory) as session:
            current = session.execute(
                select(workflow_runs)
                .where(workflow_runs.c.id == run_id)
                .with_for_update()
            ).mappings().one_or_none()
            changed = None
            if (
                current is not None
                and WorkflowStatus(current["status"])
                not in TERMINAL_WORKFLOW_STATUSES
                and current["cancellation_requested_at"] is None
            ):
                ensure_workflow_transition(
                    WorkflowStatus(current["status"]), WorkflowStatus.SUCCEEDED
                )
                changed = session.execute(
                    update(workflow_runs)
                    .where(workflow_runs.c.id == run_id)
                    .where(workflow_runs.c.status == current["status"])
                    .values(
                        status=WorkflowStatus.SUCCEEDED.value,
                        output={"code": outcome_code, **dict(output)},
                        error_code=None,
                        error_message=None,
                        available_at=None,
                        updated_at=now,
                        finished_at=now,
                    )
                )
            if changed is not None and changed.rowcount:
                self._wake_parent(session, run_id, now)
        run = self.get(run_id)
        assert run is not None
        return run

    def fail_run(
        self,
        run_id: str,
        code: str,
        message: str,
        *,
        output: Mapping[str, Any] | None = None,
    ) -> WorkflowRun:
        now = utcnow()
        with transaction_scope(self.session_factory) as session:
            current = session.execute(
                select(workflow_runs)
                .where(workflow_runs.c.id == run_id)
                .with_for_update()
            ).mappings().one_or_none()
            changed = None
            if (
                current is not None
                and WorkflowStatus(current["status"])
                not in TERMINAL_WORKFLOW_STATUSES
                and current["cancellation_requested_at"] is None
            ):
                ensure_workflow_transition(
                    WorkflowStatus(current["status"]), WorkflowStatus.FAILED
                )
                changed = session.execute(
                    update(workflow_runs)
                    .where(workflow_runs.c.id == run_id)
                    .where(workflow_runs.c.status == current["status"])
                    .values(
                        status=WorkflowStatus.FAILED.value,
                        output=dict(output or {}),
                        error_code=code,
                        error_message=message,
                        available_at=None,
                        updated_at=now,
                        finished_at=now,
                    )
                )
            if changed is not None and changed.rowcount:
                self._wake_parent(session, run_id, now)
        run = self.get(run_id)
        assert run is not None
        return run

    def request_cancel(
        self, run_id: str, *, reason: str = "UserRequested"
    ) -> WorkflowRun:
        now = utcnow()
        with transaction_scope(self.session_factory) as session:
            current = session.execute(
                select(workflow_runs)
                .where(workflow_runs.c.id == run_id)
                .with_for_update()
            ).mappings().one_or_none()
            if current is None or WorkflowStatus(current["status"]) in TERMINAL_WORKFLOW_STATUSES:
                raise WorkflowConflictError("workflow already finished or does not exist")
            if current["cancellation_requested_at"] is not None:
                raise WorkflowConflictError("workflow cancellation already requested")
            ensure_workflow_transition(
                WorkflowStatus(current["status"]), WorkflowStatus.CANCELLING
            )
            changed = session.execute(
                update(workflow_runs)
                .where(workflow_runs.c.id == run_id)
                .where(workflow_runs.c.status.not_in([status.value for status in TERMINAL_WORKFLOW_STATUSES]))
                .values(
                    status=WorkflowStatus.CANCELLING.value,
                    cancellation_requested_at=now,
                    cancellation_reason=reason,
                    updated_at=now,
                )
            )
            if changed.rowcount != 1:
                raise WorkflowConflictError("workflow already finished or does not exist")
            self._enqueue_wakeup(session, run_id, now)
        run = self.get(run_id)
        assert run is not None
        return run

    def enqueue_wakeup(self, run_id: str, available_at: datetime | None = None) -> None:
        with transaction_scope(self.session_factory) as session:
            self._enqueue_wakeup(session, run_id, available_at or utcnow())

    def claim_outbox(self, limit: int = 50) -> list[dict[str, Any]]:
        now = utcnow()
        with transaction_scope(self.session_factory) as session:
            session.execute(
                update(workflow_dispatch_outbox)
                .where(workflow_dispatch_outbox.c.status == "Delivering")
                .where(workflow_dispatch_outbox.c.updated_at < now - timedelta(minutes=1))
                .values(status="Pending", updated_at=now)
            )
            rows = session.execute(
                select(workflow_dispatch_outbox)
                .where(workflow_dispatch_outbox.c.status == "Pending")
                .where(workflow_dispatch_outbox.c.available_at <= now)
                .order_by(workflow_dispatch_outbox.c.available_at)
                .limit(limit)
                .with_for_update(skip_locked=True)
            ).mappings().all()
            ids = [row["id"] for row in rows]
            if ids:
                session.execute(
                    update(workflow_dispatch_outbox)
                    .where(workflow_dispatch_outbox.c.id.in_(ids))
                    .values(
                        status="Delivering",
                        delivery_attempts=workflow_dispatch_outbox.c.delivery_attempts + 1,
                        updated_at=now,
                    )
                )
            return [dict(row) for row in rows]

    def mark_outbox_delivered(self, outbox_id: str) -> None:
        now = utcnow()
        with transaction_scope(self.session_factory) as session:
            session.execute(
                update(workflow_dispatch_outbox)
                .where(workflow_dispatch_outbox.c.id == outbox_id)
                .values(status="Delivered", delivered_at=now, updated_at=now, last_error=None)
            )

    def release_outbox(self, outbox_id: str, error: str) -> None:
        with transaction_scope(self.session_factory) as session:
            session.execute(
                update(workflow_dispatch_outbox)
                .where(workflow_dispatch_outbox.c.id == outbox_id)
                .values(status="Pending", last_error=error[:2000], updated_at=utcnow())
            )

    def append_log_event(
        self,
        stream_id: str,
        *,
        producer_seq: int,
        channel: str,
        data: str,
        metadata: Mapping[str, Any] | None = None,
    ) -> bool:
        now = utcnow()
        with transaction_scope(self.session_factory) as session:
            stream = session.execute(
                select(execution_log_streams)
                .where(execution_log_streams.c.id == stream_id)
                .with_for_update()
            ).mappings().one_or_none()
            if stream is None or stream["status"] == "Complete":
                return False
            latest_cursor = stream["latest_cursor"]
            cursor = int(latest_cursor if latest_cursor is not None else -1) + 1
            try:
                # Duplicate producer sequences are expected after reconnects.
                # Isolate the unique-constraint conflict in a savepoint so a
                # PostgreSQL transaction remains usable by append_command_chunk.
                with session.begin_nested():
                    session.execute(
                        execution_log_events.insert().values(
                            stream_id=stream_id,
                            cursor=cursor,
                            producer_seq=producer_seq,
                            channel=channel,
                            data=data,
                            metadata=dict(metadata or {}),
                            created_at=now,
                        )
                    )
            except IntegrityError:
                return True
            retained = int(stream["retained_chars"] or 0) + len(data)
            truncated_before = stream["truncated_before_cursor"]
            if retained > self.log_max_chars:
                rows = session.execute(
                    select(
                        execution_log_events.c.cursor,
                        func.length(execution_log_events.c.data).label("size"),
                    )
                    .where(execution_log_events.c.stream_id == stream_id)
                    .order_by(execution_log_events.c.cursor)
                ).mappings().all()
                for event in rows:
                    if retained <= self.log_max_chars:
                        break
                    session.execute(
                        delete(execution_log_events)
                        .where(execution_log_events.c.stream_id == stream_id)
                        .where(execution_log_events.c.cursor == event["cursor"])
                    )
                    retained -= int(event["size"] or 0)
                    truncated_before = int(event["cursor"])
            session.execute(
                update(execution_log_streams)
                .where(execution_log_streams.c.id == stream_id)
                .values(
                    retained_chars=retained,
                    truncated_before_cursor=truncated_before,
                    latest_cursor=cursor,
                    updated_at=now,
                )
            )
        return True

    def complete_external_attempt(
        self,
        attempt_id: str,
        *,
        output: Mapping[str, Any],
    ) -> bool:
        """Idempotently completes an externally executed node and wakes its workflow."""
        now = utcnow()
        with transaction_scope(self.session_factory) as session:
            identity = session.execute(
                select(
                    workflow_node_attempts.c.node_run_id,
                    workflow_node_attempts.c.status,
                ).where(workflow_node_attempts.c.id == attempt_id)
            ).mappings().one_or_none()
            if identity is None or identity["status"] != AttemptStatus.WAITING_EXTERNAL.value:
                return False
            node = session.execute(
                select(workflow_node_runs)
                .where(workflow_node_runs.c.id == identity["node_run_id"])
                .with_for_update()
            ).mappings().one_or_none()
            if node is None or node["status"] != NodeStatus.WAITING_EXTERNAL.value:
                return False
            attempt = session.execute(
                select(workflow_node_attempts)
                .where(workflow_node_attempts.c.id == attempt_id)
                .with_for_update()
            ).mappings().one_or_none()
            if attempt is None or attempt["status"] != AttemptStatus.WAITING_EXTERNAL.value:
                return False
            ensure_node_transition(
                NodeStatus(node["status"]), NodeStatus.SUCCEEDED
            )
            session.execute(
                update(workflow_node_attempts)
                .where(workflow_node_attempts.c.id == attempt_id)
                .values(
                    status=AttemptStatus.SUCCEEDED.value,
                    lease_expires_at=None,
                    finished_at=now,
                )
            )
            node_changed = session.execute(
                update(workflow_node_runs)
                .where(workflow_node_runs.c.id == node["id"])
                .where(workflow_node_runs.c.status == NodeStatus.WAITING_EXTERNAL.value)
                .values(status=NodeStatus.SUCCEEDED.value, output=dict(output), finished_at=now)
            )
            if node_changed.rowcount != 1:
                raise WorkflowClaimLostError("external workflow node claim was lost")
            self._close_attempt_stream(session, attempt_id, now)
            self._enqueue_wakeup(session, str(node["workflow_run_id"]), now)
            return True

    def fail_external_attempt(
        self,
        attempt_id: str,
        *,
        code: str,
        message: str,
        retryable: bool,
    ) -> bool:
        attempt = self.get_attempt(attempt_id)
        if attempt is None or attempt.status != AttemptStatus.WAITING_EXTERNAL:
            return False
        self.fail_node(
            attempt.node_run_id,
            attempt.id,
            category=(FailureCategory.TRANSIENT if retryable else FailureCategory.PERMANENT),
            code=code,
            message=message,
            retryable=retryable,
        )
        return True

    def read_log_events(
        self, stream_id: str, *, after_cursor: int = -1, limit: int = 200
    ) -> dict[str, Any] | None:
        with read_session_scope(self.session_factory) as session:
            stream = session.execute(
                select(execution_log_streams).where(execution_log_streams.c.id == stream_id)
            ).mappings().one_or_none()
            if stream is None:
                return None
            rows = session.execute(
                select(execution_log_events)
                .where(execution_log_events.c.stream_id == stream_id)
                .where(execution_log_events.c.cursor > after_cursor)
                .order_by(execution_log_events.c.cursor)
                .limit(limit + 1)
            ).mappings().all()
            has_more = len(rows) > limit
            visible = rows[:limit]
            items = [dict(row) for row in visible]
            next_cursor = int(items[-1]["cursor"]) if items else after_cursor
            truncated_before = stream["truncated_before_cursor"]
            return {
                "items": items,
                "next_cursor": next_cursor,
                "has_more": has_more,
                "complete": stream["status"] == "Complete",
                "truncated_before_cursor": truncated_before,
                "reset_required": (
                    truncated_before is not None and after_cursor < int(truncated_before)
                ),
            }

    def _finish_node(
        self,
        node_run_id: str,
        attempt_id: str,
        status: NodeStatus,
        output: dict[str, Any],
    ) -> None:
        now = utcnow()
        with transaction_scope(self.session_factory) as session:
            node = session.execute(
                select(workflow_node_runs)
                .where(workflow_node_runs.c.id == node_run_id)
                .with_for_update()
            ).mappings().one_or_none()
            if node is None:
                raise KeyError("workflow node run not found")
            if node["status"] not in {
                NodeStatus.RUNNING.value,
                NodeStatus.WAITING_EXTERNAL.value,
            }:
                raise WorkflowClaimLostError("workflow node claim was lost")
            ensure_node_transition(NodeStatus(node["status"]), status)
            attempt_changed = session.execute(
                update(workflow_node_attempts)
                .where(workflow_node_attempts.c.id == attempt_id)
                .where(workflow_node_attempts.c.status.in_([AttemptStatus.RUNNING.value, AttemptStatus.WAITING_EXTERNAL.value]))
                .values(
                    status=AttemptStatus.SUCCEEDED.value,
                    lease_expires_at=None,
                    finished_at=now,
                )
            )
            node_changed = session.execute(
                update(workflow_node_runs)
                .where(workflow_node_runs.c.id == node_run_id)
                .where(
                    workflow_node_runs.c.status.in_(
                        [
                            NodeStatus.RUNNING.value,
                            NodeStatus.WAITING_EXTERNAL.value,
                        ]
                    )
                )
                .values(status=status.value, output=output, finished_at=now, available_at=None)
            )
            if attempt_changed.rowcount != 1 or node_changed.rowcount != 1:
                raise WorkflowClaimLostError("workflow node claim was lost")
            self._close_attempt_stream(session, attempt_id, now)
            self._enqueue_wakeup(session, str(node["workflow_run_id"]), now)

    def _release_blocked_nodes(self, session, run_id: str) -> None:
        rows = session.execute(
            select(workflow_node_runs)
            .where(workflow_node_runs.c.workflow_run_id == run_id)
            .where(workflow_node_runs.c.status == NodeStatus.BLOCKED.value)
        ).mappings().all()
        if not rows:
            return
        statuses = {
            row["node_key"]: row["status"]
            for row in session.execute(
                select(workflow_node_runs.c.node_key, workflow_node_runs.c.status)
                .where(workflow_node_runs.c.workflow_run_id == run_id)
            ).mappings().all()
        }
        for row in rows:
            dependencies = list(row["dependencies"] or [])
            if all(statuses.get(key) in {NodeStatus.SUCCEEDED.value, NodeStatus.SKIPPED.value} for key in dependencies):
                ensure_node_transition(NodeStatus.BLOCKED, NodeStatus.READY)
                session.execute(
                    update(workflow_node_runs)
                    .where(workflow_node_runs.c.id == row["id"])
                    .where(workflow_node_runs.c.status == NodeStatus.BLOCKED.value)
                    .values(status=NodeStatus.READY.value)
                )

    def _refresh_waiting_children(self, session, run_id: str, now: datetime) -> None:
        rows = session.execute(
            select(workflow_node_runs)
            .where(workflow_node_runs.c.workflow_run_id == run_id)
            .where(workflow_node_runs.c.status == NodeStatus.WAITING_CHILD.value)
        ).mappings().all()
        for node in rows:
            child = session.execute(
                select(workflow_runs).where(workflow_runs.c.id == node["child_workflow_run_id"])
            ).mappings().one_or_none()
            if child is None or WorkflowStatus(child["status"]) not in TERMINAL_WORKFLOW_STATUSES:
                continue
            attempt = session.execute(
                select(workflow_node_attempts)
                .where(workflow_node_attempts.c.node_run_id == node["id"])
                .order_by(workflow_node_attempts.c.attempt.desc())
                .limit(1)
            ).mappings().one()
            child_succeeded = child["status"] == WorkflowStatus.SUCCEEDED.value
            allow_failure = bool(dict(node.get("input") or {}).get("allow_failure"))
            if child_succeeded or allow_failure:
                ensure_node_transition(
                    NodeStatus(node["status"]), NodeStatus.SUCCEEDED
                )
                session.execute(
                    update(workflow_node_attempts)
                    .where(workflow_node_attempts.c.id == attempt["id"])
                    .values(status=AttemptStatus.SUCCEEDED.value, finished_at=now)
                )
                session.execute(
                    update(workflow_node_runs)
                    .where(workflow_node_runs.c.id == node["id"])
                    .values(
                        status=NodeStatus.SUCCEEDED.value,
                        output={
                            **dict(child["output"] or {}),
                            "child_status": child["status"],
                            "child_error_code": child["error_code"],
                            "child_error_message": child["error_message"],
                        },
                        finished_at=now,
                    )
                )
                self._close_attempt_stream(session, str(attempt["id"]), now)
            else:
                ensure_node_transition(
                    NodeStatus(node["status"]), NodeStatus.FAILED
                )
                session.execute(
                    update(workflow_node_attempts)
                    .where(workflow_node_attempts.c.id == attempt["id"])
                    .values(
                        status=AttemptStatus.FAILED.value,
                        failure_category=FailureCategory.PERMANENT.value,
                        error_code=child["error_code"] or "CHILD_WORKFLOW_FAILED",
                        error_message=child["error_message"] or "child workflow failed",
                        finished_at=now,
                    )
                )
                session.execute(
                    update(workflow_node_runs)
                    .where(workflow_node_runs.c.id == node["id"])
                    .values(
                        status=NodeStatus.FAILED.value,
                        error_code=child["error_code"] or "CHILD_WORKFLOW_FAILED",
                        error_message=child["error_message"] or "child workflow failed",
                        finished_at=now,
                    )
                )

    def _cancel_run(self, session, run_id: str, now: datetime) -> None:
        children = session.execute(
            select(workflow_runs.c.id, workflow_runs.c.status)
            .where(
                workflow_runs.c.id.in_(
                    select(workflow_node_runs.c.child_workflow_run_id)
                    .where(workflow_node_runs.c.workflow_run_id == run_id)
                    .where(workflow_node_runs.c.child_workflow_run_id.is_not(None))
                )
            )
        ).mappings().all()
        active_child_ids = [
            str(child["id"])
            for child in children
            if WorkflowStatus(child["status"]) not in TERMINAL_WORKFLOW_STATUSES
        ]
        if active_child_ids:
            cancellable_child_statuses = {
                WorkflowStatus.QUEUED,
                WorkflowStatus.RUNNING,
                WorkflowStatus.WAITING,
            }
            for child in children:
                child_status = WorkflowStatus(child["status"])
                if child_status in cancellable_child_statuses:
                    ensure_workflow_transition(
                        child_status, WorkflowStatus.CANCELLING
                    )
            session.execute(
                update(workflow_runs)
                .where(workflow_runs.c.id.in_(active_child_ids))
                .where(
                    workflow_runs.c.status.in_(
                        [status.value for status in cancellable_child_statuses]
                    )
                )
                .values(status=WorkflowStatus.CANCELLING.value, cancellation_requested_at=now, updated_at=now)
            )
            for child_id in active_child_ids:
                self._enqueue_wakeup(session, child_id, now)
        active_nodes = session.execute(
            select(workflow_node_runs.c.status)
            .where(workflow_node_runs.c.workflow_run_id == run_id)
            .where(workflow_node_runs.c.status.not_in([status.value for status in TERMINAL_NODE_STATUSES]))
        ).scalars().all()
        for status in active_nodes:
            ensure_node_transition(NodeStatus(status), NodeStatus.CANCELLED)
        session.execute(
            update(workflow_node_runs)
            .where(workflow_node_runs.c.workflow_run_id == run_id)
            .where(workflow_node_runs.c.status.not_in([status.value for status in TERMINAL_NODE_STATUSES]))
            .values(status=NodeStatus.CANCELLED.value, finished_at=now)
        )
        active_stream_ids = select(workflow_node_attempts.c.log_stream_id).where(
            workflow_node_attempts.c.node_run_id.in_(
                select(workflow_node_runs.c.id).where(
                    workflow_node_runs.c.workflow_run_id == run_id
                )
            )
        ).where(workflow_node_attempts.c.log_stream_id.is_not(None))
        session.execute(
            update(execution_log_streams)
            .where(execution_log_streams.c.id.in_(active_stream_ids))
            .where(execution_log_streams.c.status != "Complete")
            .values(status="Complete", updated_at=now, finished_at=now)
        )
        session.execute(
            update(workflow_node_attempts)
            .where(
                workflow_node_attempts.c.node_run_id.in_(
                    select(workflow_node_runs.c.id).where(workflow_node_runs.c.workflow_run_id == run_id)
                )
            )
            .where(workflow_node_attempts.c.status.in_([AttemptStatus.RUNNING.value, AttemptStatus.WAITING_EXTERNAL.value]))
            .values(
                status=AttemptStatus.CANCELLED.value,
                lease_expires_at=None,
                finished_at=now,
            )
        )
        if active_child_ids:
            resume_at = now + timedelta(seconds=1)
            session.execute(
                update(workflow_runs)
                .where(workflow_runs.c.id == run_id)
                .values(status=WorkflowStatus.CANCELLING.value, available_at=resume_at, updated_at=now)
            )
            self._enqueue_wakeup(session, run_id, resume_at)
        else:
            ensure_workflow_transition(
                WorkflowStatus.CANCELLING, WorkflowStatus.CANCELLED
            )
            session.execute(
                update(workflow_runs)
                .where(workflow_runs.c.id == run_id)
                .values(status=WorkflowStatus.CANCELLED.value, error_code="CANCELLED", updated_at=now, finished_at=now)
            )
            self._wake_parent(session, run_id, now)

    def _close_attempt_stream(self, session, attempt_id: str, now: datetime) -> None:
        stream_id = session.scalar(
            select(workflow_node_attempts.c.log_stream_id).where(workflow_node_attempts.c.id == attempt_id)
        )
        if stream_id:
            session.execute(
                update(execution_log_streams)
                .where(execution_log_streams.c.id == stream_id)
                .values(status="Complete", updated_at=now, finished_at=now)
            )

    def _wake_parent(self, session, child_run_id: str, now: datetime) -> None:
        parent_run_id = session.scalar(
            select(workflow_runs.c.parent_run_id).where(workflow_runs.c.id == child_run_id)
        )
        if parent_run_id:
            self._enqueue_wakeup(session, str(parent_run_id), now)

    def _enqueue_wakeup(self, session, run_id: str, available_at: datetime) -> None:
        event_id = str(uuid.uuid4())
        now = utcnow()
        session.execute(
            workflow_dispatch_outbox.insert().values(
                id=event_id,
                workflow_run_id=run_id,
                deduplication_key=f"{run_id}:{event_id}",
                status="Pending",
                available_at=available_at,
                delivery_attempts=0,
                last_error=None,
                created_at=now,
                updated_at=now,
                delivered_at=None,
            )
        )

    @staticmethod
    def _run_values(run: WorkflowRun) -> dict[str, Any]:
        values = vars(run).copy()
        values["status"] = run.status.value
        return values

    @staticmethod
    def _run_from_row(row) -> WorkflowRun:
        values = dict(row)
        values["status"] = WorkflowStatus(values["status"])
        values["input"] = dict(values.get("input") or {})
        values["output"] = dict(values.get("output") or {})
        return WorkflowRun(**values)

    @staticmethod
    def _node_from_row(row) -> WorkflowNodeRun:
        values = dict(row)
        values["status"] = NodeStatus(values["status"])
        values["input"] = dict(values.get("input") or {})
        values["output"] = dict(values.get("output") or {})
        values["dependencies"] = list(values.get("dependencies") or [])
        values["retry_policy"] = dict(values.get("retry_policy") or {})
        return WorkflowNodeRun(**values)

    @staticmethod
    def _attempt_from_row(row) -> WorkflowNodeAttempt:
        values = dict(row)
        values["status"] = AttemptStatus(values["status"])
        if values.get("failure_category"):
            values["failure_category"] = FailureCategory(values["failure_category"])
        return WorkflowNodeAttempt(**values)
