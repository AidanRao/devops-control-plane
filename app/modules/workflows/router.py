from fastapi import APIRouter, Depends, HTTPException, Query
from ..projects.access import ProjectAccess, require_workflow_read, require_workflow_write
from ..auth.service import require_current_user
from ..users.domain import User

from .dependencies import get_workflow_launcher, get_workflow_repository
from .repository import PostgresWorkflowRepository, WorkflowConflictError
from .schemas import (
    WorkflowActionResponse,
    WorkflowBacklogByTypeView,
    WorkflowBacklogView,
    WorkflowLogResponse,
    WorkflowNodeAttemptView,
    WorkflowNodeRunView,
    WorkflowRunView,
)
from ...shared.utils import utcnow
from .service import WorkflowLauncher


router = APIRouter()


@router.get("/workflow-runs/backlog", response_model=WorkflowBacklogView)
def get_workflow_backlog(
    repository: PostgresWorkflowRepository = Depends(get_workflow_repository),
) -> WorkflowBacklogView:
    backlog = repository.get_backlog()
    by_type = []
    for workflow_type, counts in sorted(backlog["by_type"].items()):
        queued = counts.get("Queued", 0)
        running = counts.get("Running", 0)
        waiting = counts.get("Waiting", 0)
        cancelling = counts.get("Cancelling", 0)
        by_type.append(
            WorkflowBacklogByTypeView(
                type=workflow_type,
                queued=queued,
                running=running,
                waiting=waiting,
                cancelling=cancelling,
                active=queued + running + waiting + cancelling,
            )
        )
    return WorkflowBacklogView(
        queued=backlog["queued"],
        running=backlog["running"],
        waiting=backlog["waiting"],
        cancelling=backlog["cancelling"],
        active=backlog["queued"] + backlog["running"] + backlog["waiting"] + backlog["cancelling"],
        oldestQueuedAt=backlog["oldest_queued_at"],
        generatedAt=utcnow(),
        byType=by_type,
    )


def workflow_view(repository: PostgresWorkflowRepository, run) -> WorkflowRunView:
    nodes = repository.list_nodes(run.id)
    return WorkflowRunView(
        id=run.id,
        type=run.type,
        definition_version=run.definition_version,
        status=run.status.value,
        input=run.input,
        output=run.output,
        resource_type=run.resource_type,
        resource_id=run.resource_id,
        root_run_id=run.root_run_id,
        parent_run_id=run.parent_run_id,
        parent_node_run_id=run.parent_node_run_id,
        retry_of_run_id=run.retry_of_run_id,
        error_code=run.error_code,
        error_message=run.error_message,
        cancellation_requested_at=run.cancellation_requested_at,
        cancellation_reason=run.cancellation_reason,
        created_at=run.created_at,
        updated_at=run.updated_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
        nodes=[
            WorkflowNodeRunView(
                id=node.id,
                key=node.node_key,
                kind=node.node_kind,
                status=node.status.value,
                input=node.input,
                output=node.output,
                dependencies=node.dependencies,
                child_workflow_run_id=node.child_workflow_run_id,
                error_code=node.error_code,
                error_message=node.error_message,
                started_at=node.started_at,
                finished_at=node.finished_at,
                attempts=[
                    WorkflowNodeAttemptView(
                        id=attempt.id,
                        attempt=attempt.attempt,
                        status=attempt.status.value,
                        failure_category=(
                            attempt.failure_category.value
                            if attempt.failure_category
                            else None
                        ),
                        error_code=attempt.error_code,
                        error_message=attempt.error_message,
                        retryable=attempt.retryable,
                        execution_ref=attempt.execution_ref,
                        log_stream_id=attempt.log_stream_id,
                        next_retry_at=attempt.next_retry_at,
                        lease_expires_at=attempt.lease_expires_at,
                        heartbeat_at=attempt.heartbeat_at,
                        started_at=attempt.started_at,
                        finished_at=attempt.finished_at,
                    )
                    for attempt in repository.list_attempts(node.id)
                ],
            )
            for node in nodes
        ],
    )


@router.get("/workflow-runs/{run_id}", response_model=WorkflowRunView)
def get_workflow_run(
    run_id: str,
    access: ProjectAccess | None = Depends(require_workflow_read),
    repository: PostgresWorkflowRepository = Depends(get_workflow_repository),
) -> WorkflowRunView:
    run = repository.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="workflow run not found")
    return workflow_view(repository, run)


@router.post(
    "/workflow-runs/{run_id}/cancel",
    response_model=WorkflowActionResponse,
    status_code=202,
)
def cancel_workflow_run(
    run_id: str,
    access: ProjectAccess | None = Depends(require_workflow_write),
    launcher: WorkflowLauncher = Depends(get_workflow_launcher),
) -> WorkflowActionResponse:
    try:
        run = launcher.cancel(run_id)
    except WorkflowConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return WorkflowActionResponse(id=run.id, status=run.status.value)


@router.post(
    "/workflow-runs/{run_id}/retry",
    response_model=WorkflowActionResponse,
    status_code=202,
)
def retry_workflow_run(
    run_id: str,
    user: User = Depends(require_current_user),
    access: ProjectAccess | None = Depends(require_workflow_write),
    launcher: WorkflowLauncher = Depends(get_workflow_launcher),
) -> WorkflowActionResponse:
    try:
        run = launcher.retry(run_id, requested_by=user.id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except WorkflowConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return WorkflowActionResponse(id=run.id, status=run.status.value)


@router.get(
    "/workflow-node-attempts/{attempt_id}/logs",
    response_model=WorkflowLogResponse,
)
def get_workflow_attempt_logs(
    attempt_id: str,
    after_cursor: int = Query(-1, ge=-1),
    limit: int = Query(200, ge=1, le=500),
    access: ProjectAccess | None = Depends(require_workflow_read),
    repository: PostgresWorkflowRepository = Depends(get_workflow_repository),
) -> WorkflowLogResponse:
    attempt = repository.get_attempt(attempt_id)
    if attempt is None or not attempt.log_stream_id:
        raise HTTPException(status_code=404, detail="workflow attempt log not found")
    result = repository.read_log_events(
        attempt.log_stream_id,
        after_cursor=after_cursor,
        limit=limit,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="workflow log stream not found")
    return WorkflowLogResponse(**result)
