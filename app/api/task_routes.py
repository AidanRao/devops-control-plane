from fastapi import Depends
from .dependencies import ApiDependencies, get_api_dependencies
from ._shared import *
from ._shared import (
    _container_action_response,
    _container_logs_view,
    _container_resource_history_view,
    _container_status_view,
    _deployment_view,
    _image_build_view,
    _image_namespace_view,
    _image_registry_catalog_response,
    _image_registry_view,
    _image_repository_detail_view,
    _image_repository_view,
    _image_tag_view,
    _map_domain_error,
    _map_registry_client_error,
    _project_environment_view,
    _project_network_view,
    _project_view,
    _service_view,
)

router = APIRouter()

@router.post("/service-build-prechecks", response_model=BuildPrecheckView)
async def create_service_build_precheck_endpoint(
    body: BuildPrecheckRequest,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> BuildPrecheckView:

    task = deps.task_service.submit(
        celery_task_name="devops.run_build_precheck",
        task_type="build-precheck",
        resource_type="build-precheck",
        resource_id="pending",
        payload=body.model_dump(),
        max_attempts=2,
    )
    from dataclasses import asdict
    from ..deployments.prechecks import create_precheck_groups

    return BuildPrecheckView(
        id=task.id,
        status=task.status.value,
        input=body.model_dump(),
        groups=[asdict(group) for group in create_precheck_groups()],
    )


@router.get("/service-build-prechecks/{precheck_id}")
async def get_service_build_precheck_endpoint(precheck_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
):
    from dataclasses import asdict
    from ..deployments.prechecks import create_precheck_groups

    task = deps.task_repository.get(precheck_id)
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
async def get_unified_task_endpoint(task_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
):

    task = deps.task_repository.get(task_id)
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
async def cancel_unified_task_endpoint(task_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
):
    from ..tasks.domain import TaskStatus

    task = deps.task_repository.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="task not found")
    if task.status in {
        TaskStatus.SUCCEEDED,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
        TaskStatus.TIMED_OUT,
    }:
        raise HTTPException(status_code=409, detail="task already finished")
    deps.task_repository.transition(
        task.id,
        {TaskStatus.PENDING, TaskStatus.RUNNING},
        TaskStatus.CANCELLING,
    )
    cancelled = deps.task_service.cancel(task.id)
    return {"id": task.id, "status": cancelled.status.value}


@router.post("/tasks/{task_id}/retry", status_code=202)
async def retry_unified_task_endpoint(task_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
):
    from ..tasks.domain import TaskStatus

    previous = deps.task_repository.get(task_id)
    if previous is None:
        raise HTTPException(status_code=404, detail="task not found")
    if previous.status not in {
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
        TaskStatus.TIMED_OUT,
    }:
        raise HTTPException(status_code=409, detail="only failed or cancelled tasks can be retried")
    celery_tasks = {
        "deployment": "devops.run_deployment",
        "image-build": "devops.run_image_build",
        "build-precheck": "devops.run_build_precheck",
    }
    celery_task_name = celery_tasks.get(previous.type)
    if celery_task_name is None:
        raise HTTPException(status_code=422, detail="task type does not support retry")
    retried = deps.task_service.submit(
        celery_task_name=celery_task_name,
        task_type=previous.type,
        resource_type=previous.resource_type,
        resource_id=previous.resource_id,
        payload=previous.input,
        requested_by=previous.requested_by,
        max_attempts=previous.max_attempts,
    )
    return {"id": retried.id, "status": retried.status.value, "retryOf": previous.id}







