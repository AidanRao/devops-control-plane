from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TaskStatus(StrEnum):
    PENDING = "Pending"
    RUNNING = "Running"
    SUCCEEDED = "Succeeded"
    FAILED = "Failed"
    CANCELLING = "Cancelling"
    CANCELLED = "Cancelled"
    TIMED_OUT = "TimedOut"


TERMINAL_STATUSES = {
    TaskStatus.SUCCEEDED,
    TaskStatus.FAILED,
    TaskStatus.CANCELLED,
    TaskStatus.TIMED_OUT,
}


@dataclass
class Task:
    id: str
    celery_task_id: str
    type: str
    status: TaskStatus
    resource_type: str
    resource_id: str
    requested_by: str = "system"
    idempotency_key: str | None = None
    attempt: int = 0
    max_attempts: int = 3
    error_code: str | None = None
    error_message: str | None = None
    input: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
    started_at: datetime | None = None
    finished_at: datetime | None = None


@dataclass(frozen=True)
class TaskBacklogByType:
    type: str
    pending: int = 0
    running: int = 0
    cancelling: int = 0

    @property
    def active(self) -> int:
        return self.pending + self.running + self.cancelling


@dataclass(frozen=True)
class TaskBacklog:
    pending: int
    running: int
    cancelling: int
    oldest_pending_at: datetime | None
    by_type: list[TaskBacklogByType] = field(default_factory=list)

    @property
    def active(self) -> int:
        return self.pending + self.running + self.cancelling

