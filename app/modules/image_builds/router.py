from fastapi import APIRouter, Depends, HTTPException, Query
from ..projects.access import ProjectAccess, require_project_read, require_project_write
from ..auth.service import require_current_user
from ..users.domain import User

from ...bootstrap.presenters import _image_build_view, _map_domain_error
from ..workflows.schemas import CreateWorkflowResponse
from .dependencies import ImageBuildDependencies, get_image_build_dependencies
from .schemas import (
    BuildPrecheckRequest,
    BuildPrecheckView,
    CreateImageBuildRequest,
    ImageBuildBranchesResponse,
    ImageBuildsResponse,
    ImageBuildView,
)
from dataclasses import asdict
from .prechecks import create_precheck_groups
from ..workflows.domain import NodeStatus, WorkflowStatus

router = APIRouter()


_RUNNING_NODE_STATUSES = {
    NodeStatus.RUNNING,
    NodeStatus.WAITING_EXTERNAL,
    NodeStatus.WAITING_RETRY,
    NodeStatus.WAITING_CHILD,
}
_TERMINAL_FAILED_WORKFLOW_STATUSES = {
    WorkflowStatus.FAILED,
    WorkflowStatus.TIMED_OUT,
    WorkflowStatus.CANCELLED,
}


def _build_precheck_status(status: WorkflowStatus) -> str:
    if status == WorkflowStatus.QUEUED:
        return "Pending"
    if status == WorkflowStatus.SUCCEEDED:
        return "Succeeded"
    if status in _TERMINAL_FAILED_WORKFLOW_STATUSES:
        return "Failed"
    return "Running"


def _build_precheck_groups(nodes, workflow_status: WorkflowStatus) -> list[dict]:
    nodes_by_key = {node.node_key: node for node in nodes}
    workflow_failed = workflow_status in _TERMINAL_FAILED_WORKFLOW_STATUSES
    groups = create_precheck_groups()
    for group in groups:
        for item in group.items:
            node = nodes_by_key.get(item.key)
            if node is None:
                if workflow_failed:
                    item.status = "Skipped"
                continue
            if node.status == NodeStatus.SUCCEEDED:
                item.status = "Succeeded"
            elif node.status == NodeStatus.FAILED:
                item.status = "Failed"
            elif node.status in {NodeStatus.SKIPPED, NodeStatus.CANCELLED}:
                item.status = "Skipped"
            elif node.status in _RUNNING_NODE_STATUSES:
                item.status = "Running"
            elif workflow_failed:
                item.status = "Skipped"
            item.message = node.error_message or ""

        statuses = {item.status for item in group.items}
        if "Failed" in statuses:
            group.status = "Failed"
        elif "Running" in statuses:
            group.status = "Running"
        elif statuses == {"Succeeded"}:
            group.status = "Succeeded"
        elif statuses <= {"Skipped"}:
            group.status = "Failed"
        else:
            group.status = "Pending"
    return [asdict(group) for group in groups]


@router.post(
    "/projects/{project_id}/service-build-prechecks",
    response_model=BuildPrecheckView,
)
def create_service_build_precheck_endpoint(
    project_id: str,
    body: BuildPrecheckRequest,
    user: User = Depends(require_current_user),
    access: ProjectAccess = Depends(require_project_write),
    deps: ImageBuildDependencies = Depends(get_image_build_dependencies),
) -> BuildPrecheckView:
    workflow = deps.workflow_launcher.start(
        workflow_type="build-precheck",
        workflow_input=body.model_dump(),
        resource_type="build-precheck",
        resource_id="pending",
        project_id=project_id,
        requested_by=user.id,
    )
    return BuildPrecheckView(
        id=workflow.id,
        status=_build_precheck_status(workflow.status),
        input=body.model_dump(),
        groups=[asdict(group) for group in create_precheck_groups()],
    )


@router.get(
    "/projects/{project_id}/service-build-prechecks/{workflow_run_id}",
    response_model=BuildPrecheckView,
)
def get_service_build_precheck_endpoint(
    project_id: str,
    workflow_run_id: str,
    deps: ImageBuildDependencies = Depends(get_image_build_dependencies),
    access: ProjectAccess = Depends(require_project_read),
) -> BuildPrecheckView:
    workflow = deps.workflow_repository.get(workflow_run_id)
    if workflow is None or workflow.type != "build-precheck":
        raise HTTPException(status_code=404, detail="build precheck not found")
    return BuildPrecheckView(
        id=workflow.id,
        status=_build_precheck_status(workflow.status),
        input=workflow.input,
        groups=_build_precheck_groups(
            deps.workflow_repository.list_nodes(workflow.id),
            workflow.status,
        ),
    )

@router.post(
    "/projects/{project_id}/services/{service_id}/image-builds",
    response_model=CreateWorkflowResponse,
)
async def create_image_build_endpoint(
    project_id: str,
    service_id: str,
    body: CreateImageBuildRequest,
    user: User = Depends(require_current_user),
    access: ProjectAccess = Depends(require_project_write),
    deps: ImageBuildDependencies = Depends(get_image_build_dependencies),
) -> CreateWorkflowResponse:
    try:
        with deps.workflow_launcher.unit_of_work():
            build = deps.image_build_service.start_build(
                project_id,
                service_id,
                body.git_branch,
                body.image_tag,
                tag_mode=body.tag_mode,
                commit_sha=body.commit_sha,
            )
            workflow = deps.workflow_launcher.start(
                workflow_type="image-build",
                workflow_input={
                    "build_id": build.id,
                    "project_id": project_id,
                    "service_id": service_id,
                },
                resource_type="image-build",
                resource_id=build.id,
                project_id=project_id,
                requested_by=user.id,
            )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return CreateWorkflowResponse(id=build.id, workflowRunId=workflow.id)


@router.get(
    "/projects/{project_id}/services/{service_id}/image-builds",
    response_model=ImageBuildsResponse,
)
async def list_image_builds_endpoint(
    project_id: str,
    service_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    access: ProjectAccess = Depends(require_project_read),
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
    access: ProjectAccess = Depends(require_project_read),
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
    access: ProjectAccess = Depends(require_project_read),
    deps: ImageBuildDependencies = Depends(get_image_build_dependencies),
) -> ImageBuildView:
    build = deps.image_build_service.get_build(build_id)
    if build is None:
        raise HTTPException(status_code=404, detail="image build not found")
    workflow = deps.workflow_repository.get_for_resource("image-build", build.id)
    return _image_build_view(build, workflow_run_id=workflow.id if workflow else None)
