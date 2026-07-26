from __future__ import annotations

from sqlalchemy import exists, select, update

from ..modules.deployments.models import deployments
from ..modules.deliveries.models import delivery_runs
from ..modules.tasks.commands import AgentCommandStore
from ..modules.tasks.domain import TaskStatus, utcnow
from ..modules.tasks.models import tasks


def reconcile_persisted_tasks(session_factory) -> int:
    """Close durable tasks that can no longer make forward progress."""
    changed = AgentCommandStore(session_factory).reconcile_stale_tasks()
    now = utcnow()
    active_statuses = [
        TaskStatus.PENDING.value,
        TaskStatus.RUNNING.value,
        TaskStatus.CANCELLING.value,
    ]
    resource_exists = exists(
        select(deployments.c.id).where(deployments.c.id == tasks.c.resource_id)
    )
    with session_factory.begin() as session:
        orphaned = session.execute(
            update(tasks)
            .where(tasks.c.type == "deployment")
            .where(tasks.c.status.in_(active_statuses))
            .where(~resource_exists)
            .values(
                status=TaskStatus.FAILED.value,
                error_code="RESOURCE_NOT_FOUND",
                error_message="deployment no longer exists",
                updated_at=now,
                finished_at=now,
            )
        )
        changed += int(orphaned.rowcount or 0)
        delivery_exists = exists(
            select(delivery_runs.c.id).where(delivery_runs.c.id == tasks.c.resource_id)
        )
        orphaned_deliveries = session.execute(
            update(tasks)
            .where(tasks.c.type == "delivery")
            .where(tasks.c.status.in_(active_statuses))
            .where(~delivery_exists)
            .values(
                status=TaskStatus.FAILED.value,
                error_code="RESOURCE_NOT_FOUND",
                error_message="delivery run no longer exists",
                updated_at=now,
                finished_at=now,
            )
        )
        changed += int(orphaned_deliveries.rowcount or 0)
    return changed
