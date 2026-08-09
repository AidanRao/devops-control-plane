from __future__ import annotations

from typing import Protocol


class WorkflowResourceLinker(Protocol):
    def link(
        self, resource_type: str, resource_id: str, workflow_run_id: str
    ) -> None: ...


class NullWorkflowResourceLinker:
    def link(
        self, resource_type: str, resource_id: str, workflow_run_id: str
    ) -> None:
        return None
