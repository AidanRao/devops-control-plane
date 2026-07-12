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

@router.post(
    "/projects/{project_id}/services/{service_id}/deployments",
    response_model=CreateTaskResponse,
)
async def create_deployment_endpoint(
    project_id: str,
    service_id: str,
    body: CreateDeploymentRequest,
    deps: ApiDependencies = Depends(get_api_dependencies),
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
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> DeploymentsResponse:
    return DeploymentsResponse(
        items=[
            _deployment_view(item)
            for item in deps.deployment_service.list_deployments(project_id, service_id, env)
        ]
    )


@router.get("/deployments/{deployment_id}", response_model=DeploymentView)
async def get_deployment_endpoint(deployment_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> DeploymentView:
    deployment = deps.deployment_service.get_deployment(deployment_id)
    if deployment is None:
        raise HTTPException(status_code=404, detail="deployment not found")
    return _deployment_view(deployment)


@router.post(
    "/projects/{project_id}/services/{service_id}/image-builds",
    response_model=CreateTaskResponse,
)
async def create_image_build_endpoint(
    project_id: str,
    service_id: str,
    body: CreateImageBuildRequest,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> CreateTaskResponse:
    try:
        build = deps.image_build_service.start_build(
            project_id,
            service_id,
            body.git_branch,
            body.image_tag,
            tag_mode=body.tag_mode,
            commit_sha=body.commit_sha,
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)

    task = deps.task_service.submit(
        celery_task_name="devops.run_image_build",
        task_type="image-build",
        resource_type="image-build",
        resource_id=build.id,
        payload={"project_id": project_id, "service_id": service_id},
    )
    return CreateTaskResponse(id=build.id, taskId=task.id)


@router.get(
    "/projects/{project_id}/services/{service_id}/image-builds",
    response_model=ImageBuildsResponse,
)
async def list_image_builds_endpoint(
    project_id: str,
    service_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ImageBuildsResponse:
    result = deps.image_build_service.list_builds(
        project_id,
        service_id,
        page=page,
        page_size=page_size,
    )
    return ImageBuildsResponse(
        items=[_image_build_view(item) for item in result.items],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
    )


@router.get(
    "/projects/{project_id}/services/{service_id}/image-build-branches",
    response_model=ImageBuildBranchesResponse,
)
async def list_image_build_branches_endpoint(
    project_id: str,
    service_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ImageBuildBranchesResponse:
    try:
        return ImageBuildBranchesResponse(
            items=await deps.image_build_service.list_remote_branches(project_id, service_id)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.get("/image-builds/{build_id}", response_model=ImageBuildView)
async def get_image_build_endpoint(build_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ImageBuildView:
    build = deps.image_build_service.get_build(build_id)
    if build is None:
        raise HTTPException(status_code=404, detail="image build not found")
    return _image_build_view(build)







