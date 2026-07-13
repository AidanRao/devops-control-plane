from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException

from ..image_builds.prechecks import create_precheck_groups
from ..image_builds.schemas import BuildPrecheckRequest, BuildPrecheckView
from .dependencies import get_task_repository, get_task_service
from .domain import TaskStatus, utcnow
from .repository import PostgresTaskRepository
from .schemas import TaskBacklogByTypeView, TaskBacklogView
from .service import TaskService


router = APIRouter()


@router.get("/tasks/backlog", response_model=TaskBacklogView)
async def get_task_backlog_endpoint(
    repository: PostgresTaskRepository = Depends(get_task_repository),
) -> TaskBacklogView:
    backlog = repository.get_backlog()
    return TaskBacklogView(
        pending=backlog.pending,
        running=backlog.running,
        cancelling=backlog.cancelling,
        active=backlog.active,
        oldestPendingAt=backlog.oldest_pending_at,
        generatedAt=utcnow(),
        byType=[
            TaskBacklogByTypeView(
                type=item.type,
                pending=item.pending,
                running=item.running,
                cancelling=item.cancelling,
                active=item.active,
            )
            for item in backlog.by_type
        ],
    )


@router.post("/service-build-prechecks", response_model=BuildPrecheckView)
async def create_service_build_precheck_endpoint(
    body: BuildPrecheckRequest,
    task_service: TaskService = Depends(get_task_service),
) -> BuildPrecheckView:
    task = task_service.submit(
        celery_task_name="devops.run_build_precheck",
        task_type="build-precheck",
        resource_type="build-precheck",
        resource_id="pending",
        payload=body.model_dump(),
        max_attempts=2,
    )
    return BuildPrecheckView(
        id=task.id,
        status=task.status.value,
        input=body.model_dump(),
        groups=[asdict(group) for group in create_precheck_groups()],
    )


@router.get("/service-build-prechecks/{precheck_id}")
async def get_service_build_precheck_endpoint(
    precheck_id: str,
    repository: PostgresTaskRepository = Depends(get_task_repository),
):
    task = repository.get(precheck_id)
    if task is None or task.type != "build-precheck":
        raise HTTPException(status_code=404, detail="build precheck not found")
    return {
        "id": task.id,
        "status": task.status.value,
        "input": task.input,
        "groups": task.result.get("groups")
        or [asdict(group) for group in create_precheck_groups()],
    }


@router.get("/tasks/{task_id}")
async def get_unified_task_endpoint(
    task_id: str,
    repository: PostgresTaskRepository = Depends(get_task_repository),
):
    task = repository.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="task not found")
    return {
        "id": task.id,
        "type": task.type,
        "status": task.status.value,
        "celeryTaskId": task.celery_task_id,
        "resourceType": task.resource_type,
        "resourceId": task.resource_id,
        "attempt": task.attempt,
        "errorCode": task.error_code,
        "errorMessage": task.error_message,
        "input": task.input,
        "result": task.result,
        "createdAt": task.created_at,
        "updatedAt": task.updated_at,
        "startedAt": task.started_at,
        "finishedAt": task.finished_at,
    }


@router.post("/tasks/{task_id}/cancel", status_code=202)
async def cancel_unified_task_endpoint(
    task_id: str,
    repository: PostgresTaskRepository = Depends(get_task_repository),
    task_service: TaskService = Depends(get_task_service),
):
    task = repository.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="task not found")
    if task.status in {
        TaskStatus.SUCCEEDED,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
        TaskStatus.TIMED_OUT,
    }:
        raise HTTPException(status_code=409, detail="task already finished")
    repository.transition(
        task.id,
        {TaskStatus.PENDING, TaskStatus.RUNNING},
        TaskStatus.CANCELLING,
    )
    cancelled = task_service.cancel(task.id)
    return {"id": task.id, "status": cancelled.status.value}


@router.post("/tasks/{task_id}/retry", status_code=202)
async def retry_unified_task_endpoint(
    task_id: str,
    repository: PostgresTaskRepository = Depends(get_task_repository),
    task_service: TaskService = Depends(get_task_service),
):
    previous = repository.get(task_id)
    if previous is None:
        raise HTTPException(status_code=404, detail="task not found")
    if previous.status not in {
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
        TaskStatus.TIMED_OUT,
    }:
        raise HTTPException(
            status_code=409,
            detail="only failed or cancelled tasks can be retried",
        )
    celery_task_name = {
        "deployment": "devops.run_deployment",
        "image-build": "devops.run_image_build",
        "build-precheck": "devops.run_build_precheck",
    }.get(previous.type)
    if celery_task_name is None:
        raise HTTPException(
            status_code=422,
            detail="task type does not support retry",
        )
    retried = task_service.submit(
        celery_task_name=celery_task_name,
        task_type=previous.type,
        resource_type=previous.resource_type,
        resource_id=previous.resource_id,
        payload=previous.input,
        requested_by=previous.requested_by,
        max_attempts=previous.max_attempts,
    )
    return {
        "id": retried.id,
        "status": retried.status.value,
        "retryOf": previous.id,
    }


__all__ = [
    "cancel_unified_task_endpoint",
    "create_service_build_precheck_endpoint",
    "get_service_build_precheck_endpoint",
    "get_task_backlog_endpoint",
    "get_unified_task_endpoint",
    "retry_unified_task_endpoint",
    "router",
]
