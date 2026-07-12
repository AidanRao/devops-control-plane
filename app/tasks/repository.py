from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from ..db.schema import tasks
from .domain import TERMINAL_STATUSES, Task, TaskStatus, utcnow


class TaskConflictError(RuntimeError):
    pass


class PostgresTaskRepository:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def create(
        self,
        *,
        task_type: str,
        resource_type: str,
        resource_id: str,
        input: dict[str, Any],
        requested_by: str = "system",
        idempotency_key: str | None = None,
        max_attempts: int = 3,
    ) -> Task:
        task_id = str(uuid.uuid4())
        task = Task(
            id=task_id,
            celery_task_id=task_id,
            type=task_type,
            status=TaskStatus.PENDING,
            resource_type=resource_type,
            resource_id=resource_id,
            input=dict(input),
            requested_by=requested_by,
            idempotency_key=idempotency_key,
            max_attempts=max(1, max_attempts),
        )
        try:
            with self.session_factory.begin() as session:
                session.execute(tasks.insert().values(**self._values(task)))
        except IntegrityError as exc:
            raise TaskConflictError("task idempotency key already exists") from exc
        return task

    def get(self, task_id: str) -> Task | None:
        with self.session_factory() as session:
            row = session.execute(select(tasks).where(tasks.c.id == task_id)).mappings().first()
            return self._from_row(row) if row else None

    def get_by_idempotency_key(self, key: str) -> Task | None:
        with self.session_factory() as session:
            row = session.execute(
                select(tasks).where(tasks.c.idempotency_key == key)
            ).mappings().first()
            return self._from_row(row) if row else None

    def transition(
        self,
        task_id: str,
        expected: set[TaskStatus],
        target: TaskStatus,
        *,
        result: dict[str, Any] | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> Task:
        now = utcnow()
        values: dict[str, Any] = {"status": target.value, "updated_at": now}
        if target == TaskStatus.RUNNING:
            values["started_at"] = now
            values["attempt"] = tasks.c.attempt + 1
        if target in TERMINAL_STATUSES:
            values["finished_at"] = now
        if result is not None:
            values["result"] = result
        values["error_code"] = error_code
        values["error_message"] = error_message
        with self.session_factory.begin() as session:
            changed = session.execute(
                update(tasks)
                .where(tasks.c.id == task_id)
                .where(tasks.c.status.in_([item.value for item in expected]))
                .values(**values)
            )
            if changed.rowcount != 1:
                raise TaskConflictError("invalid or concurrent task transition")
        task = self.get(task_id)
        assert task is not None
        return task

    def update_result(
        self,
        task_id: str,
        result: dict[str, Any],
        *,
        expected: set[TaskStatus] | None = None,
    ) -> Task:
        """Persist intermediate task output without changing its lifecycle state."""
        now = utcnow()
        statement = update(tasks).where(tasks.c.id == task_id)
        if expected is not None:
            statement = statement.where(
                tasks.c.status.in_([item.value for item in expected])
            )
        with self.session_factory.begin() as session:
            changed = session.execute(
                statement.values(result=result, updated_at=now)
            )
            if changed.rowcount != 1:
                raise TaskConflictError("invalid or concurrent task result update")
        task = self.get(task_id)
        assert task is not None
        return task

    @staticmethod
    def _values(task: Task) -> dict[str, Any]:
        values = vars(task).copy()
        values["status"] = task.status.value
        return values

    @staticmethod
    def _from_row(row) -> Task:
        values = dict(row)
        values["status"] = TaskStatus(values["status"])
        return Task(**values)
