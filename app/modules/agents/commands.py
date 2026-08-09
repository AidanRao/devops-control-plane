from __future__ import annotations

import asyncio
import re
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import select, update

from ...shared.utils import utcnow
from ...shared.transaction_context import read_session_scope, transaction_scope
from ...shared.agent_payloads import AgentPayloadCodec
from ...core.config import settings
from ...shared.execution_context import (
    current_execution_log_stream_id,
    current_workflow_node_attempt_id,
)
from ..workflows.models import execution_log_streams
from ..workflows.repository import PostgresWorkflowRepository
from .models import agent_commands


TERMINAL_COMMAND_STATUSES = {"Succeeded", "Failed", "TimedOut", "Cancelled"}
SHA256_DIGEST_PATTERN = re.compile(r"\bsha256:[0-9a-fA-F]{64}\b")
PROJECTION_BUFFER_MAX_CHARS = 256


class AgentCommandStore:
    """Durable Agent mailbox with optional Workflow attempt ownership."""

    def __init__(
        self,
        session_factory,
        output_max_chars: int | None = None,
        payload_encryption_key: str | None = None,
    ) -> None:
        self.session_factory = session_factory
        self._payload_encryption_key = (
            settings.DEPLOYMENT_SNAPSHOT_ENCRYPTION_KEY
            if payload_encryption_key is None
            else payload_encryption_key
        )
        self.workflow_repository = PostgresWorkflowRepository(
            session_factory,
            log_max_chars=512 * 1024 if output_max_chars is None else output_max_chars,
        )

    def enqueue(
        self,
        *,
        command_id: str,
        agent_id: str,
        operation: str,
        event: str,
        payload: dict[str, Any],
        persisted_payload: dict[str, Any] | None = None,
        encrypt_payload: bool = False,
        timeout_seconds: int,
        workflow_node_attempt_id: str | None = None,
        log_stream_id: str | None = None,
    ) -> str:
        now = utcnow()
        owner_attempt = workflow_node_attempt_id or current_workflow_node_attempt_id.get()
        stream_id = log_stream_id or current_execution_log_stream_id.get() or str(uuid.uuid4())
        encrypted_payload = None
        stored_payload = payload
        if encrypt_payload:
            encrypted_payload = AgentPayloadCodec(
                self._payload_encryption_key
            ).encrypt(payload)
            stored_payload = dict(persisted_payload or {})
        with transaction_scope(self.session_factory) as session:
            existing = session.execute(
                select(agent_commands.c.log_stream_id).where(agent_commands.c.id == command_id)
            ).scalar_one_or_none()
            if existing:
                return str(existing)
            stream_exists = session.scalar(
                select(execution_log_streams.c.id).where(execution_log_streams.c.id == stream_id)
            )
            if stream_exists is None:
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
                agent_commands.insert().values(
                    id=command_id,
                    request_id=None,
                    external_id=command_id,
                    workflow_node_attempt_id=owner_attempt,
                    log_stream_id=stream_id,
                    agent_id=agent_id,
                    event=event,
                    operation=operation,
                    payload=stored_payload,
                    encrypted_payload=encrypted_payload,
                    status="Pending",
                    attempt=1,
                    delivery_count=0,
                    deadline=now + timedelta(seconds=timeout_seconds),
                    result={},
                    created_at=now,
                    updated_at=now,
                    delivered_at=None,
                    finished_at=None,
                )
            )
        return stream_id

    def claim_pending(self, agent_id: str, limit: int = 10) -> list[dict[str, Any]]:
        self.reconcile_stale_commands()
        now = utcnow()
        claimed: list[dict[str, Any]] = []
        with transaction_scope(self.session_factory) as session:
            stale_deliveries = session.execute(
                select(agent_commands.c.id)
                .where(agent_commands.c.agent_id == agent_id)
                .where(agent_commands.c.request_id.is_(None))
                .where(agent_commands.c.status == "Delivered")
                .where(agent_commands.c.updated_at < now - timedelta(seconds=15))
                .with_for_update(skip_locked=True)
            ).scalars().all()
            if stale_deliveries:
                session.execute(
                    update(agent_commands)
                    .where(agent_commands.c.id.in_(stale_deliveries))
                    .values(status="Pending", updated_at=now)
                )
            rows = session.execute(
                select(agent_commands)
                .where(agent_commands.c.agent_id == agent_id)
                .where(agent_commands.c.request_id.is_(None))
                .where(agent_commands.c.status == "Pending")
                .where(agent_commands.c.deadline > now)
                .order_by(agent_commands.c.created_at)
                .limit(limit)
                .with_for_update(skip_locked=True)
            ).mappings().all()
            for row in rows:
                changed = session.execute(
                    update(agent_commands)
                    .where(agent_commands.c.id == row["id"])
                    .where(agent_commands.c.status == "Pending")
                    .values(
                        status="Delivered",
                        delivery_count=agent_commands.c.delivery_count + 1,
                        delivered_at=now,
                        updated_at=now,
                    )
                )
                if changed.rowcount:
                    item = dict(row)
                    if item.get("encrypted_payload"):
                        item["payload"] = AgentPayloadCodec(
                            self._payload_encryption_key
                        ).decrypt(str(item["encrypted_payload"]))
                    item.pop("encrypted_payload", None)
                    claimed.append(item)
        return claimed

    def release_delivery(self, command_id: str) -> None:
        with transaction_scope(self.session_factory) as session:
            session.execute(
                update(agent_commands)
                .where(agent_commands.c.id == command_id)
                .where(agent_commands.c.status == "Delivered")
                .values(status="Pending", updated_at=utcnow())
            )

    def get(self, command_id: str) -> dict[str, Any] | None:
        with read_session_scope(self.session_factory) as session:
            row = session.execute(
                select(agent_commands).where(agent_commands.c.id == command_id)
            ).mappings().one_or_none()
            return dict(row) if row else None

    def mark_accepted(self, command_id: str) -> None:
        with transaction_scope(self.session_factory) as session:
            session.execute(
                update(agent_commands)
                .where(agent_commands.c.id == command_id)
                .where(agent_commands.c.status.in_(["Pending", "Delivered"]))
                .values(status="Running", updated_at=utcnow())
            )

    def record_progress(self, command_id: str, payload: dict[str, Any]) -> None:
        command = self.get(command_id)
        if command is None:
            return
        self.workflow_repository.append_log_event(
            command["log_stream_id"],
            producer_seq=int(
                payload.get("seq")
                or payload.get("eventId")
                or payload.get("sentAt")
                or 0
            ),
            channel="progress",
            data=str(payload.get("message") or ""),
            metadata=payload,
        )
        with transaction_scope(self.session_factory) as session:
            session.execute(
                update(agent_commands)
                .where(agent_commands.c.id == command_id)
                .where(agent_commands.c.status.in_(["Pending", "Delivered", "Running"]))
                .values(status="Running", updated_at=utcnow())
            )

    def record_result(self, command_id: str, payload: dict[str, Any]) -> None:
        status = str(payload.get("status") or ("Succeeded" if payload.get("exitCode") == 0 else "Failed"))
        now = utcnow()
        with transaction_scope(self.session_factory) as session:
            command = session.execute(
                select(agent_commands).where(agent_commands.c.id == command_id)
            ).mappings().one_or_none()
            if command is None:
                return
            result = {**dict(command.get("result") or {}), **payload}
            result.pop("_projectionBuffer", None)
            changed = session.execute(
                update(agent_commands)
                .where(agent_commands.c.id == command_id)
                .where(agent_commands.c.status.in_(["Pending", "Delivered", "Running"]))
                .values(status=status, result=result, updated_at=now, finished_at=now)
            )
            if changed.rowcount and command["log_stream_id"]:
                session.execute(
                    update(execution_log_streams)
                    .where(execution_log_streams.c.id == command["log_stream_id"])
                        .values(status="Complete", updated_at=now, finished_at=now)
                )
            owner_attempt = command["workflow_node_attempt_id"]
            if not changed.rowcount or not owner_attempt:
                return
            if status == "Succeeded":
                output = self.get_command_result(command_id)
                self.workflow_repository.complete_external_attempt(
                    str(owner_attempt),
                    output=dict((output or {}).get("result") or payload),
                )
            else:
                code = str(payload.get("code") or f"AGENT_COMMAND_{status.upper()}")
                message = str(payload.get("message") or f"agent command {status.lower()}")
                self.workflow_repository.fail_external_attempt(
                    str(owner_attempt),
                    code=code,
                    message=message,
                    retryable=self._is_retryable_failure(status, code),
                )

    @staticmethod
    def _is_retryable_failure(status: str, code: str) -> bool:
        normalized = code.strip().upper()
        if status == "TimedOut":
            return True
        if normalized in {
            "AGENT_OFFLINE",
            "AGENT_UNAVAILABLE",
            "COMMAND_EXPIRED",
            "COMMAND_TIMEOUT",
            "CONNECTION_ERROR",
            "OPERATION_TIMEOUT",
            "RUNTIME_UNAVAILABLE",
        }:
            return True
        return normalized.startswith(("NETWORK_", "REGISTRY_UNAVAILABLE"))

    def append_command_chunk(self, command_id: str, payload: dict[str, Any]) -> bool:
        with transaction_scope(self.session_factory) as session:
            agent_id = str(payload.get("agentId") or "")
            statement = select(agent_commands).where(
                (agent_commands.c.id == command_id)
                | (
                    (agent_commands.c.external_id == command_id)
                    & (agent_commands.c.agent_id == agent_id)
                )
            )
            command = session.execute(statement.with_for_update()).mappings().one_or_none()
            if command is None:
                return False
            if command["status"] in TERMINAL_COMMAND_STATUSES:
                return True
            sequence = int(payload.get("seq") or 0)
            stdout = str(payload.get("stdoutChunk") or "")
            stderr = str(payload.get("stderrChunk") or "")
            if stdout:
                self.workflow_repository.append_log_event(
                    command["log_stream_id"],
                    producer_seq=sequence * 2,
                    channel="stdout",
                    data=stdout,
                )
                self._project_stdout(session, command, stdout)
            if stderr:
                self.workflow_repository.append_log_event(
                    command["log_stream_id"],
                    producer_seq=sequence * 2 + 1,
                    channel="stderr",
                    data=stderr,
                )
            if payload.get("isFinal"):
                self.record_result(
                    str(command["id"]),
                    {"exitCode": payload.get("exitCode")},
                )
            else:
                session.execute(
                    update(agent_commands)
                    .where(agent_commands.c.id == command["id"])
                    .where(agent_commands.c.status.in_(["Pending", "Delivered", "Running"]))
                    .values(status="Running", updated_at=utcnow())
                )
            return True

    @staticmethod
    def _project_stdout(session, command, stdout: str) -> None:
        projection = dict((command.get("payload") or {}).get("outputProjection") or {})
        if projection.get("type") != "sha256_digest":
            return
        field = str(projection.get("field") or "")
        if not field:
            return
        result = dict(command.get("result") or {})
        buffer = (str(result.get("_projectionBuffer") or "") + stdout)[
            -PROJECTION_BUFFER_MAX_CHARS:
        ]
        match = SHA256_DIGEST_PATTERN.search(buffer)
        result["_projectionBuffer"] = buffer
        if match is not None:
            result[field] = match.group(0).lower()
        session.execute(
            update(agent_commands)
            .where(agent_commands.c.id == command["id"])
            .values(result=result, updated_at=utcnow())
        )

    def get_command_output(
        self,
        command_id: str,
        *,
        after_seq: int = -1,
        limit: int | None = 200,
    ) -> dict[str, Any] | None:
        command = self.get(command_id)
        if command is None:
            return None
        result = self.workflow_repository.read_log_events(
            command["log_stream_id"],
            after_cursor=after_seq,
            limit=limit or 100000,
        )
        if result is None:
            return None
        return {
            "items": [
                {
                    "seq": event["cursor"],
                    "stdout": event["data"] if event["channel"] == "stdout" else "",
                    "stderr": event["data"] if event["channel"] == "stderr" else "",
                }
                for event in result["items"]
            ],
            "next_seq": result["next_cursor"],
            "truncated": result["truncated_before_cursor"] is not None,
            "status": command["status"],
            "has_more": result["has_more"],
        }

    def get_command_result(self, command_id: str) -> dict[str, Any] | None:
        command = self.get(command_id)
        if command is None:
            return None
        output = self.get_command_output(command_id, limit=None)
        result = dict(command.get("result") or {})
        result["stdout"] = "".join(item["stdout"] for item in (output or {}).get("items", []))
        result["stderr"] = "".join(item["stderr"] for item in (output or {}).get("items", []))
        result["outputTruncated"] = bool((output or {}).get("truncated"))
        return {**command, "result": result}

    async def wait(self, command_id: str, timeout_seconds: int) -> dict[str, Any]:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout_seconds
        while loop.time() < deadline:
            row = await asyncio.to_thread(self.get, command_id)
            if row and row["status"] in TERMINAL_COMMAND_STATUSES:
                return row
            await asyncio.sleep(0.5)
        self.record_result(
            command_id,
            {"status": "TimedOut", "code": "COMMAND_TIMEOUT", "message": "agent command timed out"},
        )
        return {"id": command_id, "status": "TimedOut", "result": {"code": "COMMAND_TIMEOUT"}}

    def reconcile_stale_commands(self) -> int:
        now = utcnow()
        attempts: list[str] = []
        with transaction_scope(self.session_factory) as session:
            stale = session.execute(
                select(
                    agent_commands.c.id,
                    agent_commands.c.workflow_node_attempt_id,
                )
                .where(agent_commands.c.status.in_(["Pending", "Delivered", "Running"]))
                .where(agent_commands.c.deadline <= now)
                .with_for_update(skip_locked=True)
            ).mappings().all()
            command_ids = [str(row["id"]) for row in stale]
            attempts = [
                str(row["workflow_node_attempt_id"])
                for row in stale
                if row["workflow_node_attempt_id"] is not None
            ]
            if command_ids:
                session.execute(
                    update(agent_commands)
                    .where(agent_commands.c.id.in_(command_ids))
                    .values(
                        status="TimedOut",
                        result={
                            "code": "COMMAND_EXPIRED",
                            "message": "command expired before completion",
                        },
                        updated_at=now,
                        finished_at=now,
                    )
                )
            for attempt_id in set(attempts):
                self.workflow_repository.fail_external_attempt(
                    attempt_id,
                    code="COMMAND_EXPIRED",
                    message="agent command expired before completion",
                    retryable=True,
                )
        return len(command_ids)

    def cancel_workflow_attempt_commands(self, attempt_id: str) -> int:
        now = utcnow()
        cancellations: list[dict[str, str]] = []
        with transaction_scope(self.session_factory) as session:
            rows = session.execute(
                select(agent_commands)
                .where(agent_commands.c.workflow_node_attempt_id == attempt_id)
                .where(agent_commands.c.status.in_(["Pending", "Delivered", "Running"]))
            ).mappings().all()
            for row in rows:
                session.execute(
                    update(agent_commands)
                    .where(agent_commands.c.id == row["id"])
                    .values(status="Cancelled", updated_at=now, finished_at=now)
                )
                cancellations.append(
                    {
                        "agent_id": str(row["agent_id"]),
                        "event": ("command.cancel" if row["operation"] == "shell.command" else "runtime.operation.cancel"),
                        "reference_key": ("commandId" if row["operation"] == "shell.command" else "operationId"),
                        "reference_id": str(row["id"]),
                    }
                )
            for cancellation in cancellations:
                self.enqueue(
                    command_id=str(uuid.uuid4()),
                    agent_id=cancellation["agent_id"],
                    event=cancellation["event"],
                    operation="cancel",
                    payload={
                        cancellation["reference_key"]: cancellation["reference_id"]
                    },
                    timeout_seconds=30,
                )
        return len(rows)


DurableAgentCommandStore = AgentCommandStore
