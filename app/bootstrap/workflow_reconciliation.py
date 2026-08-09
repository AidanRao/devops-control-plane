from __future__ import annotations

from sqlalchemy import update

from ..modules.agents.commands import AgentCommandStore
from ..modules.workflows.models import workflow_dispatch_outbox
from ..modules.workflows.repository import PostgresWorkflowRepository
from ..shared.utils import utcnow


def reconcile_persisted_workflows(session_factory) -> int:
    """Recover durable commands and outbox deliveries after process restarts."""

    changed = PostgresWorkflowRepository(session_factory).expire_stale_attempts()
    changed += AgentCommandStore(session_factory).reconcile_stale_commands()
    with session_factory.begin() as session:
        released = session.execute(
            update(workflow_dispatch_outbox)
            .where(workflow_dispatch_outbox.c.status == "Delivering")
            .values(status="Pending", updated_at=utcnow())
        )
        changed += int(released.rowcount or 0)
    return changed
