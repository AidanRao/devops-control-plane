from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from ..projects.access import ProjectAccess, require_project_read, require_project_write
from ..auth.service import require_current_user
from ..users.domain import User

from ...bootstrap.presenters import _deployment_view, _image_build_view
from ...shared.deployment_snapshots import DeploymentSnapshotCodec
from ..workflows.schemas import CreateWorkflowResponse
from .dependencies import DeliveryDependencies, get_delivery_dependencies
from .schemas import (
    DeliveryRecordDetailView,
    DeliveryRecordFacets,
    DeliveryRecordsResponse,
    DeliveryRecordView,
    DeliveryRunsResponse,
    DeliveryRunView,
    RedeployDeliveryRecordRequest,
    RollbackDeliveryRecordRequest,
    RollbackPreviewResponse,
)
from .service import DeliveryRecordActive
from .domain import GitDeliverySource, ImageDeliverySource


router = APIRouter()

_DELIVERY_STATE_TO_PUBLIC_STATUS = {
    "READY": "Ready",
    "ERROR": "Error",
    "BUILDING": "Running",
    "INITIALIZING": "Pending",
    "BLOCKED": "Canceled",
}
_EMPTY_DELIVERY_STATUS = "__empty__"


def _source_view(source) -> dict:
    if isinstance(source, GitDeliverySource):
        return {
            "type": "git",
            "reference_type": source.reference_type,
            "branch": source.branch,
            "commit_sha": source.commit_sha,
            "message": source.message,
            "github_metadata": source.github_metadata,
        }
    assert isinstance(source, ImageDeliverySource)
    return {
        "type": "image",
        "repository_id": source.repository_id,
        "repository": source.repository,
        "short_repository": source.short_repository,
        "tag": source.tag,
        "digest": source.digest,
    }


def _delivery_statuses_from_state(state: str | None) -> list[str]:
    if state is None:
        return []
    normalized = state.strip()
    if normalized == "empty":
        return [_EMPTY_DELIVERY_STATUS]
    states = [value.strip().upper() for value in normalized.split(",")]
    invalid = next(
        (
            value
            for value in states
            if not value or value not in _DELIVERY_STATE_TO_PUBLIC_STATUS
        ),
        None,
    )
    if invalid is not None:
        raise HTTPException(
            status_code=422,
            detail=f"unsupported delivery state: {invalid}",
        )
    return list(
        dict.fromkeys(_DELIVERY_STATE_TO_PUBLIC_STATUS[value] for value in states)
    )


def delivery_view(run) -> DeliveryRunView:
    return DeliveryRunView(
        id=run.id,
        project_id=run.project_id,
        service_id=run.service_id,
        trigger_id=run.trigger_id,
        source=_source_view(run.source),
        pushed_at=run.pushed_at,
        status=run.status,
        image_build_id=run.image_build_id,
        trigger_payload=run.trigger_payload,
        error_message=run.error_message,
        targets=[
            {
                "environment_name": target.environment_name,
                "status": target.status,
                "deployment_id": target.deployment_id,
                "error_message": target.error_message,
            }
            for target in run.targets
        ],
        created_at=run.created_at,
        updated_at=run.updated_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
    )


@router.get("/projects/{project_id}/services/{service_id}/delivery-runs", response_model=DeliveryRunsResponse)
async def list_delivery_runs(
    project_id: str,
    service_id: str,
    access: ProjectAccess = Depends(require_project_read),
    deps: DeliveryDependencies = Depends(get_delivery_dependencies),
) -> DeliveryRunsResponse:
    return DeliveryRunsResponse(items=[delivery_view(run) for run in deps.delivery_service.list_runs(project_id, service_id)])


@router.get("/delivery-runs/{delivery_run_id}", response_model=DeliveryRunView)
async def get_delivery_run(
    delivery_run_id: str,
    access: ProjectAccess = Depends(require_project_read),
    deps: DeliveryDependencies = Depends(get_delivery_dependencies),
) -> DeliveryRunView:
    run = deps.delivery_service.get_run(delivery_run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="delivery run not found")
    return delivery_view(run)


def _duration_seconds(record, deployment=None) -> int | None:
    started_at = record.run.started_at
    if started_at is None:
        return None
    terminal = record.public_status in {"Ready", "Error", "Canceled"}
    ended_at = (
        deployment.finished_at
        if deployment is not None and deployment.finished_at is not None
        else record.run.finished_at
        if terminal
        else datetime.now(timezone.utc)
    )
    if ended_at is None:
        return None
    normalized_start = (
        started_at.replace(tzinfo=timezone.utc)
        if started_at.tzinfo is None
        else started_at
    )
    normalized_end = (
        ended_at.replace(tzinfo=timezone.utc)
        if ended_at.tzinfo is None
        else ended_at
    )
    return max(0, int((normalized_end - normalized_start).total_seconds()))


def _record_trigger(run) -> tuple[str, str | None]:
    if run.trigger_id.startswith(("manual:", "manual-image:")):
        return "manual", None
    for trigger_type in ("redeploy", "rollback"):
        if not run.trigger_id.startswith(f"{trigger_type}:"):
            continue
        metadata = run.trigger_payload.get(trigger_type)
        source_id = (
            metadata.get("source_delivery_target_id")
            if isinstance(metadata, dict)
            else None
        )
        return trigger_type, str(source_id) if source_id else None
    return "push", None


def _record_view(record, delivery_service) -> DeliveryRecordView:
    deployment = (
        delivery_service.deployment_service.get_deployment(
            record.target.deployment_id
        )
        if record.target.deployment_id
        else None
    )
    build = (
        delivery_service.image_build_service.get_build(record.run.image_build_id)
        if record.run.image_build_id
        else None
    )
    image_repository = ""
    if build is not None:
        suffix = f":{build.image_tag}"
        image_repository = (
            build.resolved_image[: -len(suffix)]
            if build.resolved_image.endswith(suffix)
            else build.resolved_image
        )
    elif deployment is not None:
        suffix = f":{deployment.image_tag}"
        image_repository = (
            deployment.resolved_image[: -len(suffix)]
            if deployment.resolved_image.endswith(suffix)
            else deployment.resolved_image
        )
    elif isinstance(record.run.source, ImageDeliverySource):
        image_repository = record.run.source.repository
    trigger_type, source_delivery_target_id = _record_trigger(record.run)
    return DeliveryRecordView(
        id=record.target.id,
        delivery_run_id=record.run.id,
        deployment_id=record.target.deployment_id,
        image_build_id=record.run.image_build_id,
        project_id=record.run.project_id,
        service_id=record.run.service_id,
        environment=record.target.environment_name,
        status=record.public_status,
        duration_seconds=_duration_seconds(record, deployment),
        source=_source_view(record.run.source),
        trigger_type=trigger_type,
        source_delivery_target_id=source_delivery_target_id,
        pushed_at=record.run.pushed_at,
        image_repository=image_repository,
        image_tag=(
            build.image_tag
            if build
            else deployment.image_tag
            if deployment
            else record.run.source.tag
            if isinstance(record.run.source, ImageDeliverySource)
            else ""
        ),
        image_digest=(
            build.image_digest
            if build
            else deployment.image_digest
            if deployment
            else record.run.source.digest
            if isinstance(record.run.source, ImageDeliverySource)
            else ""
        ),
        deployed_at=(
            deployment.finished_at
            if deployment and deployment.finished_at
            else deployment.created_at
            if deployment
            else None
        ),
        error_message=record.target.error_message or record.run.error_message,
    )


@router.get(
    "/projects/{project_id}/services/{service_id}/delivery-records",
    response_model=DeliveryRecordsResponse,
)
async def list_delivery_records(
    project_id: str,
    service_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    branch: list[str] = Query(default=[]),
    environment: list[str] = Query(default=[]),
    state: str | None = None,
    pushed_from: datetime | None = None,
    pushed_to: datetime | None = None,
    access: ProjectAccess = Depends(require_project_read),
    deps: DeliveryDependencies = Depends(get_delivery_dependencies),
) -> DeliveryRecordsResponse:
    statuses = _delivery_statuses_from_state(state)
    result = deps.delivery_service.list_records(
        project_id,
        service_id,
        page=page,
        page_size=page_size,
        branches=branch,
        environments=environment,
        statuses=statuses,
        pushed_from=pushed_from,
        pushed_to=pushed_to,
    )
    return DeliveryRecordsResponse(
        items=[
            _record_view(record, deps.delivery_service) for record in result.items
        ],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
        facets=DeliveryRecordFacets(
            branches=result.branches,
            environments=result.environments,
        ),
    )


@router.get(
    "/delivery-records/{delivery_target_id}",
    response_model=DeliveryRecordDetailView,
)
async def get_delivery_record(
    delivery_target_id: str,
    access: ProjectAccess = Depends(require_project_read),
    deps: DeliveryDependencies = Depends(get_delivery_dependencies),
) -> DeliveryRecordDetailView:
    record = deps.delivery_service.get_record(delivery_target_id)
    if record is None:
        raise HTTPException(status_code=404, detail="delivery record not found")
    build = (
        deps.delivery_service.image_build_service.get_build(
            record.run.image_build_id
        )
        if record.run.image_build_id
        else None
    )
    deployment = (
        deps.delivery_service.deployment_service.get_deployment(
            record.target.deployment_id
        )
        if record.target.deployment_id
        else None
    )
    base = _record_view(record, deps.delivery_service)
    snapshot = DeploymentSnapshotCodec.public_snapshot(
        record.run.service_config_snapshot,
        record.target.environment_config_snapshot,
    )
    if deployment is not None:
        deployment_waiting_reason = ""
    elif record.public_status == "Error":
        deployment_waiting_reason = "Deployment was not started because the build failed."
    elif record.public_status == "Canceled":
        deployment_waiting_reason = "Deployment was canceled before it started."
    else:
        deployment_waiting_reason = (
            "Waiting for image deployment to start."
            if isinstance(record.run.source, ImageDeliverySource)
            else "Waiting for the image build to complete."
        )
    delivery_workflow = deps.workflow_repository.get_for_resource(
        "delivery-run", record.run.id
    )
    build_workflow = (
        deps.workflow_repository.get_for_resource("image-build", build.id)
        if build else None
    )
    deployment_workflow = (
        deps.workflow_repository.get_for_resource("deployment", deployment.id)
        if deployment else None
    )
    return DeliveryRecordDetailView(
        **base.model_dump(),
        workflow_run_id=delivery_workflow.id if delivery_workflow else "",
        trigger_id=record.run.trigger_id,
        snapshot=snapshot,
        build=(
            _image_build_view(
                build,
                workflow_run_id=build_workflow.id if build_workflow else None,
            )
            if build else None
        ),
        deployment=(
            _deployment_view(
                deployment,
                workflow_run_id=deployment_workflow.id if deployment_workflow else None,
            )
            if deployment else None
        ),
        build_reused=(
            isinstance(record.run.source, ImageDeliverySource)
            or
            (
                isinstance(record.run.trigger_payload.get("redeploy"), dict)
                and record.run.trigger_payload["redeploy"].get("image_strategy")
                == "reuse_existing"
            )
            or isinstance(record.run.trigger_payload.get("rollback"), dict)
        ),
        actions_locked=(
            record.public_status in {"Pending", "Running"}
            or record.run.status in {"Queued", "Running"}
        ),
        build_waiting_reason=(
            ""
            if build or isinstance(record.run.source, ImageDeliverySource)
            else "Waiting for the image build to start."
        ),
        deployment_waiting_reason=deployment_waiting_reason,
    )


@router.post(
    "/delivery-records/{delivery_target_id}/redeploy",
    response_model=CreateWorkflowResponse,
)
async def redeploy_delivery_record(
    delivery_target_id: str,
    body: RedeployDeliveryRecordRequest,
    deps: DeliveryDependencies = Depends(get_delivery_dependencies),
    user: User = Depends(require_current_user),
    access: ProjectAccess = Depends(require_project_write),
) -> CreateWorkflowResponse:
    try:
        with deps.workflow_launcher.unit_of_work():
            run = deps.delivery_service.redeploy_record(
                delivery_target_id,
                image_strategy=body.image_strategy,
            )
            workflow = deps.workflow_launcher.start(
                workflow_type="delivery",
                workflow_input={
                    "delivery_run_id": run.id,
                    "project_id": run.project_id,
                    "service_id": run.service_id,
                    "trigger": "redeploy",
                    "source_delivery_target_id": delivery_target_id,
                    "image_strategy": body.image_strategy,
                },
                resource_type="delivery-run",
                resource_id=run.id,
                project_id=run.project_id,
                requested_by=user.id,
            )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'")) from exc
    except DeliveryRecordActive as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return CreateWorkflowResponse(id=run.targets[0].id, workflowRunId=workflow.id)


@router.get(
    "/delivery-records/{delivery_target_id}/rollback-preview",
    response_model=RollbackPreviewResponse,
)
async def preview_delivery_rollback(
    delivery_target_id: str,
    access: ProjectAccess = Depends(require_project_read),
    deps: DeliveryDependencies = Depends(get_delivery_dependencies),
) -> RollbackPreviewResponse:
    try:
        preview = await deps.delivery_service.rollback_preview(
            delivery_target_id
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'")) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return RollbackPreviewResponse(**preview)


@router.post(
    "/delivery-records/{delivery_target_id}/rollback",
    response_model=CreateWorkflowResponse,
    status_code=202,
)
async def rollback_delivery_record(
    delivery_target_id: str,
    body: RollbackDeliveryRecordRequest,
    deps: DeliveryDependencies = Depends(get_delivery_dependencies),
    idempotency_key: Annotated[
        str | None,
        Header(
            alias="Idempotency-Key",
            max_length=200,
        ),
    ] = None,
    user: User = Depends(require_current_user),
    access: ProjectAccess = Depends(require_project_write),
) -> CreateWorkflowResponse:
    try:
        with deps.workflow_launcher.unit_of_work():
            run = await deps.delivery_service.rollback_record(
                delivery_target_id,
                config_strategy=body.config_strategy,
                request_id=idempotency_key,
            )
            workflow = deps.workflow_launcher.start(
                workflow_type="delivery",
                workflow_input={
                    "delivery_run_id": run.id,
                    "project_id": run.project_id,
                    "service_id": run.service_id,
                    "trigger": "rollback",
                    "source_delivery_target_id": delivery_target_id,
                    "config_strategy": body.config_strategy,
                },
                resource_type="delivery-run",
                resource_id=run.id,
                project_id=run.project_id,
                requested_by=user.id,
                idempotency_key=(
                    f"rollback:{run.service_id}:{idempotency_key.strip()}"
                    if idempotency_key and idempotency_key.strip()
                    else None
                ),
            )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'")) from exc
    except DeliveryRecordActive as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return CreateWorkflowResponse(id=run.targets[0].id, workflowRunId=workflow.id)


@router.delete(
    "/delivery-records/{delivery_target_id}",
    status_code=204,
)
async def delete_delivery_record(
    delivery_target_id: str,
    access: ProjectAccess = Depends(require_project_write),
    deps: DeliveryDependencies = Depends(get_delivery_dependencies),
) -> Response:
    try:
        deps.delivery_service.delete_record(delivery_target_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'")) from exc
    except DeliveryRecordActive as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return Response(status_code=204)
