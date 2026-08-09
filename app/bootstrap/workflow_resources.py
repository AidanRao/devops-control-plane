from __future__ import annotations

from sqlalchemy import update

from ..modules.deliveries.models import delivery_runs
from ..modules.deployments.models import deployments
from ..modules.image_builds.models import image_builds
from ..shared.transaction_context import transaction_scope


class PostgresWorkflowResourceLinker:
    """Application-layer adapter that keeps workflow core business-agnostic."""

    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory
        self._tables = {
            "delivery-run": delivery_runs,
            "deployment": deployments,
            "image-build": image_builds,
        }

    def link(
        self, resource_type: str, resource_id: str, workflow_run_id: str
    ) -> None:
        table = self._tables.get(resource_type)
        if table is None:
            return
        with transaction_scope(self.session_factory) as session:
            changed = session.execute(
                update(table)
                .where(table.c.id == resource_id)
                .values(workflow_run_id=workflow_run_id)
            )
            if changed.rowcount != 1:
                raise KeyError(f"{resource_type} resource not found")
