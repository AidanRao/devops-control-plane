from __future__ import annotations

import asyncio
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import select, update

from ...core.config import settings
from ...shared.output import append_limited_output
from .models import agent_commands, tasks
from .context import current_task_id
from .domain import TaskStatus, utcnow


class AgentCommandStore:
    """PostgreSQL-backed mailbox shared by Celery and the WebSocket process."""

    def __init__(self, session_factory, output_max_chars: int | None = None) -> None:
        self.session_factory = session_factory
        self.output_max_chars = (
            settings.COMMAND_OUTPUT_MAX_CHARS
            if output_max_chars is None
            else max(0, output_max_chars)
        )

    def task_id_for_resource(self, resource_id: str) -> str:
        contextual = current_task_id.get()
        if contextual:
            return contextual
        with self.session_factory() as session:
            value = session.execute(
                select(tasks.c.id)
                .where(tasks.c.resource_id == resource_id)
                .where(tasks.c.status.in_(["Pending", "Running"]))
                .order_by(tasks.c.created_at.desc())
                .limit(1)
            ).scalar_one_or_none()
        if value:
            return str(value)
        from .repository import PostgresTaskRepository
        repository = PostgresTaskRepository(self.session_factory)
        task = repository.create(
            task_type="agent-command",
            resource_type="agent",
            resource_id=resource_id or "ad-hoc",
            input={},
            max_attempts=1,
        )
        repository.transition(task.id, {TaskStatus.PENDING}, TaskStatus.RUNNING)
        return task.id

    def enqueue(
        self,
        *,
        command_id: str,
        task_id: str,
        agent_id: str,
        operation: str,
        event: str,
        payload: dict[str, Any],
        timeout_seconds: int,
    ) -> None:
        now = utcnow()
        with self.session_factory.begin() as session:
            existing = session.execute(
                select(agent_commands.c.id).where(agent_commands.c.id == command_id)
            ).scalar_one_or_none()
            if existing:
                return
            session.execute(
                agent_commands.insert().values(
                    id=command_id,
                    task_id=task_id,
                    agent_id=agent_id,
                    event=event,
                    operation=operation,
                    payload=payload,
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

    def claim_pending(self, agent_id: str, limit: int = 10) -> list[dict[str, Any]]:
        now = utcnow()
        claimed: list[dict[str, Any]] = []
        with self.session_factory.begin() as session:
            session.execute(
                update(agent_commands)
                .where(agent_commands.c.agent_id == agent_id)
                .where(agent_commands.c.status == "Delivered")
                .where(agent_commands.c.updated_at < now - timedelta(seconds=15))
                .values(status="Pending", updated_at=now)
            )
            expired = session.execute(
                select(agent_commands.c.id)
                .where(agent_commands.c.agent_id == agent_id)
                .where(agent_commands.c.status.in_(["Pending", "Delivered"]))
                .where(agent_commands.c.deadline <= now)
            ).scalars().all()
            if expired:
                session.execute(
                    update(agent_commands)
                    .where(agent_commands.c.id.in_(expired))
                    .values(
                        status="TimedOut",
                        result={"code": "COMMAND_EXPIRED", "message": "command expired before completion"},
                        updated_at=now,
                        finished_at=now,
                    )
                )
                self._reconcile_parent_tasks(session, expired, now)
            rows = session.execute(
                select(agent_commands)
                .where(agent_commands.c.agent_id == agent_id)
                .where(agent_commands.c.status == "Pending")
                .where(agent_commands.c.deadline > now)
                .order_by(agent_commands.c.created_at)
                .limit(limit)
                .with_for_update(skip_locked=True)
            ).mappings().all()
            for row in rows:
                session.execute(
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
                claimed.append(dict(row))
        return claimed

    def release_delivery(self, command_id: str) -> None:
        with self.session_factory.begin() as session:
            session.execute(
                update(agent_commands)
                .where(agent_commands.c.id == command_id)
                .where(agent_commands.c.status == "Delivered")
                .values(status="Pending", updated_at=utcnow())
            )

    def get(self, command_id: str) -> dict[str, Any] | None:
        with self.session_factory() as session:
            row = session.execute(
                select(agent_commands).where(agent_commands.c.id == command_id)
            ).mappings().first()
            return dict(row) if row else None

    def mark_accepted(self, command_id: str) -> None:
        with self.session_factory.begin() as session:
            session.execute(
                update(agent_commands)
                .where(agent_commands.c.id == command_id)
                .where(agent_commands.c.status.in_(["Pending", "Delivered"]))
                .values(status="Running", updated_at=utcnow())
            )

    def record_progress(self, command_id: str, payload: dict[str, Any]) -> None:
        with self.session_factory.begin() as session:
            row = session.execute(
                select(agent_commands.c.result).where(agent_commands.c.id == command_id)
            ).scalar_one_or_none()
            if row is None:
                return
            result = dict(row or {})
            result["progress"] = payload
            session.execute(
                update(agent_commands)
                .where(agent_commands.c.id == command_id)
                .where(agent_commands.c.status.in_(["Pending", "Delivered", "Running"]))
                .values(status="Running", result=result, updated_at=utcnow())
            )

    def record_result(self, command_id: str, payload: dict[str, Any]) -> None:
        status = payload.get("status")
        if not status:
            status = "Succeeded" if payload.get("exitCode") == 0 else "Failed"
        with self.session_factory.begin() as session:
            changed = session.execute(
                update(agent_commands)
                .where(agent_commands.c.id == command_id)
                .where(agent_commands.c.status.in_(["Pending", "Delivered", "Running"]))
                .values(
                    status=status,
                    result=payload,
                    updated_at=utcnow(),
                    finished_at=utcnow(),
                )
            )
            if changed.rowcount:
                self._reconcile_parent_tasks(session, [command_id], utcnow())

    def append_command_chunk(self, command_id: str, payload: dict[str, Any]) -> bool:
        """Persist a durable command chunk.

        Returns ``False`` only when the command belongs to the legacy command
        path. This lets the WebSocket gateway avoid writing every durable build
        chunk into both storage systems.
        """

        with self.session_factory.begin() as session:
            row = session.execute(
                select(
                    agent_commands.c.result,
                    agent_commands.c.status,
                ).where(agent_commands.c.id == command_id)
            ).mappings().one_or_none()
            if row is None:
                return False
            if row["status"] not in {"Pending", "Delivered", "Running"}:
                return True
            result = dict(row["result"] or {})
            sequence = int(payload.get("seq") or 0)
            last_sequence = result.get("lastSeq")
            if last_sequence is not None and sequence <= int(last_sequence):
                return True
            stdout, stdout_truncated = append_limited_output(
                result.get("stdout"),
                payload.get("stdoutChunk"),
                self.output_max_chars,
            )
            stderr, stderr_truncated = append_limited_output(
                result.get("stderr"),
                payload.get("stderrChunk"),
                self.output_max_chars,
            )
            result["stdout"] = stdout
            result["stderr"] = stderr
            if stdout_truncated or stderr_truncated or result.get("outputTruncated"):
                result["outputTruncated"] = True
            result["lastSeq"] = sequence
            if payload.get("exitCode") is not None:
                result["exitCode"] = payload["exitCode"]
            final = bool(payload.get("isFinal"))
            session.execute(
                update(agent_commands)
                .where(agent_commands.c.id == command_id)
                .where(agent_commands.c.status.in_(["Pending", "Delivered", "Running"]))
                .values(
                    status=("Succeeded" if result.get("exitCode") == 0 else "Failed") if final else "Running",
                    result=result,
                    updated_at=utcnow(),
                    finished_at=utcnow() if final else None,
                )
            )
            if final:
                self._reconcile_parent_tasks(session, [command_id], utcnow())
        return True

    async def wait(self, command_id: str, timeout_seconds: int) -> dict[str, Any]:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout_seconds
        while loop.time() < deadline:
            row = await asyncio.to_thread(self.get, command_id)
            if row and row["status"] in {"Succeeded", "Failed", "TimedOut", "Cancelled"}:
                return row
            await asyncio.sleep(0.5)
        with self.session_factory.begin() as session:
            changed = session.execute(
                update(agent_commands)
                .where(agent_commands.c.id == command_id)
                .where(agent_commands.c.status.in_(["Pending", "Delivered", "Running"]))
                .values(
                    status="TimedOut",
                    result={"code": "COMMAND_TIMEOUT", "message": "agent command timed out"},
                    updated_at=utcnow(),
                    finished_at=utcnow(),
                )
            )
            if changed.rowcount:
                self._reconcile_parent_tasks(session, [command_id], utcnow())
        return {"id": command_id, "status": "TimedOut", "result": {"code": "COMMAND_TIMEOUT"}}

    def reconcile_stale_tasks(self) -> int:
        """Expire abandoned commands and close their ad-hoc parent tasks."""
        now = utcnow()
        with self.session_factory.begin() as session:
            expired = session.execute(
                select(agent_commands.c.id)
                .where(agent_commands.c.status.in_(["Pending", "Delivered", "Running"]))
                .where(agent_commands.c.deadline <= now)
            ).scalars().all()
            if expired:
                session.execute(
                    update(agent_commands)
                    .where(agent_commands.c.id.in_(expired))
                    .where(agent_commands.c.status.in_(["Pending", "Delivered", "Running"]))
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
            return self._reconcile_parent_tasks(session, None, now)

    def finish_ad_hoc_task(self, task_id: str, succeeded: bool, result: dict) -> None:
        from .repository import PostgresTaskRepository, TaskConflictError
        repository = PostgresTaskRepository(self.session_factory)
        task = repository.get(task_id)
        if task is None or task.type != "agent-command" or task.status != TaskStatus.RUNNING:
            return
        try:
            repository.transition(
                task_id,
                {TaskStatus.RUNNING},
                TaskStatus.SUCCEEDED if succeeded else TaskStatus.FAILED,
                result=result,
                error_code=None if succeeded else "AGENT_COMMAND_FAILED",
                error_message=None if succeeded else str(result.get("message") or result.get("stderr") or "command failed"),
            )
        except TaskConflictError:
            pass

    def cancel_task_commands(self, task_id: str) -> int:
        now = utcnow()
        with self.session_factory.begin() as session:
            rows = session.execute(
                select(agent_commands)
                .where(agent_commands.c.task_id == task_id)
                .where(agent_commands.c.status.in_(["Pending", "Delivered", "Running"]))
            ).mappings().all()
            for row in rows:
                shell_command = row["operation"] == "shell.command"
                session.execute(
                    update(agent_commands)
                    .where(agent_commands.c.id == row["id"])
                    .values(status="Cancelled", updated_at=now, finished_at=now)
                )
                cancel_id = str(uuid.uuid4())
                session.execute(
                    agent_commands.insert().values(
                        id=cancel_id,
                        task_id=task_id,
                        agent_id=row["agent_id"],
                        event="command.cancel" if shell_command else "runtime.operation.cancel",
                        operation="cancel",
                        payload={
                            ("commandId" if shell_command else "operationId"): row["id"]
                        },
                        status="Pending",
                        attempt=1,
                        delivery_count=0,
                        deadline=now + timedelta(seconds=30),
                        result={},
                        created_at=now,
                        updated_at=now,
                        delivered_at=None,
                        finished_at=None,
                    )
                )
        return len(rows)

    @staticmethod
    def _reconcile_parent_tasks(session, command_ids, now) -> int:
        statement = (
            select(
                tasks.c.id,
                agent_commands.c.status,
                agent_commands.c.result,
            )
            .join(agent_commands, agent_commands.c.task_id == tasks.c.id)
            .where(tasks.c.type == "agent-command")
            .where(tasks.c.status == TaskStatus.RUNNING.value)
        )
        if command_ids is not None:
            statement = statement.where(agent_commands.c.id.in_(command_ids))
        rows = session.execute(statement).mappings().all()
        task_ids = {str(row["id"]) for row in rows}
        changed = 0
        for task_id in task_ids:
            commands = session.execute(
                select(agent_commands.c.status, agent_commands.c.result)
                .where(agent_commands.c.task_id == task_id)
            ).mappings().all()
            statuses = [str(command["status"]) for command in commands]
            if not statuses or any(
                status in {"Pending", "Delivered", "Running"}
                for status in statuses
            ):
                continue
            if all(status == "Succeeded" for status in statuses):
                target = TaskStatus.SUCCEEDED
                error_code = None
                error_message = None
            elif "TimedOut" in statuses:
                target = TaskStatus.TIMED_OUT
                error_code = "AGENT_COMMAND_TIMEOUT"
                error_message = "agent command timed out"
            elif all(status == "Cancelled" for status in statuses):
                target = TaskStatus.CANCELLED
                error_code = None
                error_message = None
            else:
                target = TaskStatus.FAILED
                error_code = "AGENT_COMMAND_FAILED"
                error_message = "agent command failed"
            result = dict(commands[-1]["result"] or {})
            updated = session.execute(
                update(tasks)
                .where(tasks.c.id == task_id)
                .where(tasks.c.status == TaskStatus.RUNNING.value)
                .values(
                    status=target.value,
                    result=result,
                    error_code=error_code,
                    error_message=error_message,
                    updated_at=now,
                    finished_at=now,
                )
            )
            changed += int(updated.rowcount or 0)
        return changed


# Compatibility name used by deployment wiring and focused tests.
DurableAgentCommandStore = AgentCommandStore
