from __future__ import annotations

from typing import Any

from .domain import TaskStatus
from .repository import PostgresTaskRepository


class TaskSubmissionError(RuntimeError):
    pass


class TaskService:
    def __init__(self, repository: PostgresTaskRepository, celery_app) -> None:
        self.repository = repository
        self.celery_app = celery_app

    def submit(
        self,
        *,
        celery_task_name: str,
        task_type: str,
        resource_type: str,
        resource_id: str,
        payload: dict[str, Any] | None = None,
        requested_by: str = "system",
        idempotency_key: str | None = None,
        max_attempts: int = 3,
    ):
        if idempotency_key:
            existing = self.repository.get_by_idempotency_key(idempotency_key)
            if existing is not None:
                return existing
        task = self.repository.create(
            task_type=task_type,
            resource_type=resource_type,
            resource_id=resource_id,
            input=dict(payload or {}),
            requested_by=requested_by,
            idempotency_key=idempotency_key,
            max_attempts=max_attempts,
        )
        try:
            self.celery_app.send_task(
                celery_task_name,
                args=[task.id],
                task_id=task.celery_task_id,
            )
        except Exception as exc:
            self.repository.transition(
                task.id,
                {TaskStatus.PENDING},
                TaskStatus.FAILED,
                error_code="BROKER_UNAVAILABLE",
                error_message="failed to submit task to Celery",
            )
            raise TaskSubmissionError("Celery broker is unavailable") from exc
        return task

    def cancel(self, task_id: str):
        task = self.repository.get(task_id)
        if task is None:
            raise KeyError("task not found")
        from ...infrastructure.database import SessionLocal
        from .commands import AgentCommandStore
        AgentCommandStore(SessionLocal).cancel_task_commands(task.id)
        self.celery_app.control.revoke(task.celery_task_id, terminate=True, signal="SIGTERM")
        return self.repository.transition(
            task.id,
            {TaskStatus.PENDING, TaskStatus.RUNNING, TaskStatus.CANCELLING},
            TaskStatus.CANCELLED,
        )

