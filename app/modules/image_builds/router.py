from fastapi import APIRouter, Depends, HTTPException, Query

from ...bootstrap.presenters import _image_build_view, _map_domain_error
from ..tasks.schemas import CreateTaskResponse
from .dependencies import ImageBuildDependencies, get_image_build_dependencies
from .schemas import (
    CreateImageBuildRequest,
    ImageBuildBranchesResponse,
    ImageBuildsResponse,
    ImageBuildView,
)

router = APIRouter()

@router.post(
    "/projects/{project_id}/services/{service_id}/image-builds",
    response_model=CreateTaskResponse,
)
async def create_image_build_endpoint(
    project_id: str,
    service_id: str,
    body: CreateImageBuildRequest,
    deps: ImageBuildDependencies = Depends(get_image_build_dependencies),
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
    deps: ImageBuildDependencies = Depends(get_image_build_dependencies),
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
    deps: ImageBuildDependencies = Depends(get_image_build_dependencies),
) -> ImageBuildBranchesResponse:
    try:
        return ImageBuildBranchesResponse(
            items=await deps.image_build_service.list_repository_branches(project_id, service_id)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/image-builds/{build_id}", response_model=ImageBuildView)
async def get_image_build_endpoint(
    build_id: str,
    deps: ImageBuildDependencies = Depends(get_image_build_dependencies),
) -> ImageBuildView:
    build = deps.image_build_service.get_build(build_id)
    if build is None:
        raise HTTPException(status_code=404, detail="image build not found")
    return _image_build_view(build)
