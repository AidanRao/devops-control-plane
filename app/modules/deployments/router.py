from fastapi import APIRouter, Depends, HTTPException
from ..projects.access import ProjectAccess, require_project_read

from ...bootstrap.presenters import _deployment_view
from .dependencies import DeploymentDependencies, get_deployment_dependencies
from .schemas import DeploymentsResponse, DeploymentView

router = APIRouter()

@router.get(
    "/projects/{project_id}/services/{service_id}/deployments",
    response_model=DeploymentsResponse,
)
async def list_deployments_endpoint(
    project_id: str,
    service_id: str,
    env: str | None = None,
    access: ProjectAccess = Depends(require_project_read),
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
    access: ProjectAccess = Depends(require_project_read),
    deps: DeploymentDependencies = Depends(get_deployment_dependencies),
) -> DeploymentView:
    deployment = deps.deployment_service.get_deployment(deployment_id)
    if deployment is None:
        raise HTTPException(status_code=404, detail="deployment not found")
    workflow = deps.workflow_repository.get_for_resource("deployment", deployment.id)
    return _deployment_view(deployment, workflow_run_id=workflow.id if workflow else None)
