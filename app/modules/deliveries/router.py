from fastapi import APIRouter, Depends, HTTPException

from .dependencies import DeliveryDependencies, get_delivery_dependencies
from .schemas import DeliveryRunsResponse, DeliveryRunView


router = APIRouter()


def delivery_view(run) -> DeliveryRunView:
    return DeliveryRunView(
        id=run.id,
        project_id=run.project_id,
        service_id=run.service_id,
        github_delivery_id=run.github_delivery_id,
        git_branch=run.git_branch,
        commit_sha=run.commit_sha,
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
    deps: DeliveryDependencies = Depends(get_delivery_dependencies),
) -> DeliveryRunsResponse:
    return DeliveryRunsResponse(items=[delivery_view(run) for run in deps.delivery_service.list_runs(project_id, service_id)])


@router.get("/delivery-runs/{delivery_run_id}", response_model=DeliveryRunView)
async def get_delivery_run(
    delivery_run_id: str,
    deps: DeliveryDependencies = Depends(get_delivery_dependencies),
) -> DeliveryRunView:
    run = deps.delivery_service.get_run(delivery_run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="delivery run not found")
    return delivery_view(run)
