from fastapi import APIRouter, Depends, HTTPException

from ...bootstrap.presenters import _deployment_view, _map_domain_error
from ..tasks.schemas import CreateTaskResponse
from .dependencies import DeploymentDependencies, get_deployment_dependencies
from .schemas import CreateDeploymentRequest, DeploymentsResponse, DeploymentView

router = APIRouter()

router = APIRouter()

@router.post(
    "/projects/{project_id}/services/{service_id}/deployments",
    response_model=CreateTaskResponse,
)
async def create_deployment_endpoint(
    project_id: str,
    service_id: str,
    body: CreateDeploymentRequest,
    deps: DeploymentDependencies = Depends(get_deployment_dependencies),
) -> CreateTaskResponse:
    try:
        deployment = deps.deployment_service.start_deployment(
            project_id,
            service_id,
            body.environment_name,
            body.image_tag,
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)

    task = deps.task_service.submit(
        celery_task_name="devops.run_deployment",
        task_type="deployment",
        resource_type="deployment",
        resource_id=deployment.id,
        payload={"project_id": project_id, "service_id": service_id},
    )
    return CreateTaskResponse(id=deployment.id, taskId=task.id)


@router.get(
    "/projects/{project_id}/services/{service_id}/deployments",
    response_model=DeploymentsResponse,
)
async def list_deployments_endpoint(
    project_id: str,
    service_id: str,
    env: str | None = None,
    deps: DeploymentDependencies = Depends(get_deployment_dependencies),
) -> DeploymentsResponse:
    return DeploymentsResponse(
        items=[
            _deployment_view(item)
            for item in deps.deployment_service.list_deployments(project_id, service_id, env)
        ]
    )


@router.get("/deployments/{deployment_id}", response_model=DeploymentView)
async def get_deployment_endpoint(deployment_id: str,
    deps: DeploymentDependencies = Depends(get_deployment_dependencies),
) -> DeploymentView:
    deployment = deps.deployment_service.get_deployment(deployment_id)
    if deployment is None:
        raise HTTPException(status_code=404, detail="deployment not found")
    return _deployment_view(deployment)

