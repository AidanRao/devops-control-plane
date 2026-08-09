from __future__ import annotations

import logging

from .repository import PostgresWorkflowRepository


logger = logging.getLogger(__name__)


class WorkflowOutboxDispatcher:
    def __init__(self, repository: PostgresWorkflowRepository, celery_app) -> None:
        self.repository = repository
        self.celery_app = celery_app

    def dispatch_once(self, limit: int = 50) -> int:
        dispatched = 0
        for event in self.repository.claim_outbox(limit):
            try:
                self.celery_app.send_task(
                    "devops.execute_workflow",
                    args=[event["workflow_run_id"]],
                    task_id=event["id"],
                    queue="execution",
                )
            except Exception as exc:
                logger.warning(
                    "failed to dispatch workflow outbox event %s: %s",
                    event["id"],
                    exc,
                )
                self.repository.release_outbox(event["id"], str(exc))
                continue
            self.repository.mark_outbox_delivered(event["id"])
            dispatched += 1
        return dispatched

    def reconcile_stale_attempts(self, limit: int = 50) -> int:
        return self.repository.expire_stale_attempts(limit)
