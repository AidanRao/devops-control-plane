from __future__ import annotations

from typing import Any, Mapping

from .domain import TERMINAL_WORKFLOW_STATUSES, WorkflowRun
from .registry import WorkflowRegistry
from .repository import PostgresWorkflowRepository, WorkflowConflictError
from .unit_of_work import WorkflowUnitOfWork
from .resources import NullWorkflowResourceLinker, WorkflowResourceLinker


class WorkflowSubmissionError(RuntimeError):
    pass


class WorkflowLauncher:
    def __init__(
        self,
        repository: PostgresWorkflowRepository,
        registry: WorkflowRegistry,
        resource_linker: WorkflowResourceLinker | None = None,
    ) -> None:
        self.repository = repository
        self.registry = registry
        self.resource_linker = resource_linker or NullWorkflowResourceLinker()

    def unit_of_work(self) -> WorkflowUnitOfWork:
        return WorkflowUnitOfWork(self.repository.session_factory)

    def start(
        self,
        *,
        workflow_type: str,
        workflow_input: Mapping[str, Any],
        resource_type: str,
        resource_id: str,
        project_id: str | None = None,
        requested_by: str = "system",
        idempotency_key: str | None = None,
        definition_version: int = 1,
        parent_run_id: str | None = None,
        parent_node_run_id: str | None = None,
        root_run_id: str | None = None,
        retry_of_run_id: str | None = None,
    ) -> WorkflowRun:
        definition = self.registry.definition(workflow_type, definition_version)
        graph = definition.build_graph(workflow_input)
        run = self.repository.create_run(
            workflow_type=workflow_type,
            definition_version=definition_version,
            workflow_input=workflow_input,
            graph=graph,
            resource_type=resource_type,
            resource_id=resource_id,
            project_id=project_id,
            requested_by=requested_by,
            idempotency_key=idempotency_key,
            parent_run_id=parent_run_id,
            parent_node_run_id=parent_node_run_id,
            root_run_id=root_run_id,
            retry_of_run_id=retry_of_run_id,
        )
        self.resource_linker.link(resource_type, resource_id, run.id)
        return run

    def retry(self, run_id: str, *, requested_by: str | None = None) -> WorkflowRun:
        previous = self.repository.get(run_id)
        if previous is None:
            raise KeyError("workflow run not found")
        if previous.status not in TERMINAL_WORKFLOW_STATUSES or previous.status.value == "Succeeded":
            raise WorkflowConflictError("only failed or cancelled workflows can be retried")
        return self.start(
            workflow_type=previous.type,
            definition_version=previous.definition_version,
            workflow_input=previous.input,
            resource_type=previous.resource_type,
            resource_id=previous.resource_id,
            project_id=previous.project_id,
            requested_by=requested_by or previous.requested_by,
            root_run_id=previous.root_run_id or previous.id,
            retry_of_run_id=previous.id,
        )

    def cancel(
        self, run_id: str, *, reason: str = "UserRequested"
    ) -> WorkflowRun:
        return self.repository.request_cancel(run_id, reason=reason)
