from fastapi import Depends, HTTPException, Query
from ..auth.service import require_current_user
from ..users.domain import User
from .access import (
    ProjectAccess,
    ProjectMembershipConflict,
    require_member_management,
    require_owner_transfer,
    require_project_delete,
    require_project_read,
    require_project_write,
)
from .domain import ProjectRole
from .dependencies import (
    ProjectDependencies as ApiDependencies,
    get_project_dependencies as get_api_dependencies,
)
from ...bootstrap.presenters import *
from ...bootstrap.presenters import (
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

@router.get("/projects", response_model=ProjectsResponse)
async def list_projects(
    user: User = Depends(require_current_user),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ProjectsResponse:
    project_ids = deps.project_access_service.list_project_ids(user.id)
    projects = deps.project_service.repository.list_projects_by_ids(project_ids)
    return ProjectsResponse(
        items=[
            _project_view(
                item,
                deps.project_access_service.access_for(item.id, user.id),
            )
            for item in projects
        ]
    )


@router.post("/projects", response_model=ProjectView)
async def create_project_endpoint(body: ProjectPayload,
    user: User = Depends(require_current_user),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ProjectView:
    try:
        project = deps.project_service.create_project(
            body.name, body.description, owner_user_id=user.id
        )
        return _project_view(
            project, deps.project_access_service.access_for(project.id, user.id)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.get("/projects/{project_id}", response_model=ProjectView)
async def get_project_endpoint(project_id: str,
    access: ProjectAccess = Depends(require_project_read),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ProjectView:
    project = deps.project_service.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="project not found")
    return _project_view(project, access)


@router.put("/projects/{project_id}", response_model=ProjectView)
async def update_project_endpoint(project_id: str, body: ProjectPayload,
    access: ProjectAccess = Depends(require_project_write),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ProjectView:
    try:
        return _project_view(
            deps.project_service.update_project(
                project_id,
                name=body.name,
                description=body.description,
            ), access
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.delete("/projects/{project_id}")
async def delete_project_endpoint(project_id: str,
    access: ProjectAccess = Depends(require_project_delete),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> dict:
    if not deps.project_service.delete_project(project_id):
        raise HTTPException(status_code=404, detail="project not found")
    return {"ok": True}


@router.get("/projects/{project_id}/environments", response_model=ProjectEnvironmentsResponse)
async def list_project_environments_endpoint(project_id: str,
    access: ProjectAccess = Depends(require_project_read),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ProjectEnvironmentsResponse:
    try:
        return ProjectEnvironmentsResponse(
            items=[
                _project_environment_view(item)
                for item in deps.project_environment_service.list_environments(project_id)
            ]
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post("/projects/{project_id}/environments", response_model=ProjectEnvironmentView)
async def create_project_environment_endpoint(
    project_id: str,
    body: ProjectEnvironmentPayload,
    access: ProjectAccess = Depends(require_project_write),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ProjectEnvironmentView:
    try:
        return _project_environment_view(
            deps.project_environment_service.create_environment(project_id, body.name)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post("/projects/{project_id}/environments/{name}/set-default", response_model=ProjectEnvironmentView)
async def set_default_project_environment_endpoint(project_id: str, name: str,
    access: ProjectAccess = Depends(require_project_write),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ProjectEnvironmentView:
    try:
        return _project_environment_view(
            deps.project_environment_service.set_default_environment(project_id, name)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.delete("/projects/{project_id}/environments/{name}")
async def delete_project_environment_endpoint(project_id: str, name: str,
    access: ProjectAccess = Depends(require_project_write),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> dict:
    try:
        if not deps.project_environment_service.delete_environment(project_id, name):
            raise HTTPException(status_code=404, detail="project environment not found")
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return {"ok": True}


@router.get("/projects/{project_id}/networks", response_model=ProjectNetworksResponse)
async def list_project_networks_endpoint(project_id: str,
    access: ProjectAccess = Depends(require_project_read),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ProjectNetworksResponse:
    try:
        return ProjectNetworksResponse(
            items=[
                _project_network_view(item)
                for item in deps.project_network_service.list_networks(project_id)
            ]
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post("/projects/{project_id}/networks", response_model=ProjectNetworksResponse)
async def create_project_network_endpoint(
    project_id: str,
    body: ProjectNetworkPayload,
    access: ProjectAccess = Depends(require_project_write),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ProjectNetworksResponse:
    try:
        result = deps.project_network_service.create_network(
            project_id,
            body.name,
        )
        items = result if isinstance(result, list) else [result]
        return ProjectNetworksResponse(items=[_project_network_view(item) for item in items])
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.put("/projects/{project_id}/networks/{network_id}", response_model=ProjectNetworkView)
async def update_project_network_endpoint(
    project_id: str,
    network_id: str,
    body: ProjectNetworkPayload,
    access: ProjectAccess = Depends(require_project_write),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ProjectNetworkView:
    try:
        return _project_network_view(
            deps.project_network_service.update_network(
                project_id,
                network_id,
                body.name,
            )
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.delete("/projects/{project_id}/networks/{network_id}")
async def delete_project_network_endpoint(project_id: str, network_id: str,
    access: ProjectAccess = Depends(require_project_write),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> dict:
    try:
        if not deps.project_network_service.delete_network(project_id, network_id):
            raise HTTPException(status_code=404, detail="project network not found")
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return {"ok": True}


def _member_view(member) -> ProjectMemberView:
    return ProjectMemberView(
        user=UserSummaryView(
            id=member.user_id,
            sso_user_id=member.sso_user_id,
            email=member.email,
            username=member.username,
            avatar_url=member.avatar_url,
        ),
        role=member.role.value,
        created_at=member.created_at,
        updated_at=member.updated_at,
    )


@router.get("/projects/{project_id}/members", response_model=ProjectMembersResponse)
async def list_project_members_endpoint(
    project_id: str,
    access: ProjectAccess = Depends(require_project_read),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ProjectMembersResponse:
    return ProjectMembersResponse(
        items=[
            _member_view(member)
            for member in deps.project_access_service.list_members(project_id)
        ]
    )


@router.get(
    "/projects/{project_id}/member-candidates",
    response_model=UserSummariesResponse,
)
async def list_project_member_candidates_endpoint(
    project_id: str,
    query: str = Query("", max_length=200),
    limit: int = Query(20, ge=1, le=50),
    access: ProjectAccess = Depends(require_member_management),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> UserSummariesResponse:
    return UserSummariesResponse(
        items=[
            UserSummaryView(
                id=user.id,
                sso_user_id=user.sso_user_id,
                email=user.email,
                username=user.username,
                avatar_url=user.avatar_url,
            )
            for user in deps.project_access_service.candidate_users(
                project_id, query, limit
            )
        ]
    )


@router.post("/projects/{project_id}/members", response_model=ProjectMemberView)
async def add_project_member_endpoint(
    project_id: str,
    body: ProjectMemberPayload,
    access: ProjectAccess = Depends(require_member_management),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ProjectMemberView:
    try:
        return _member_view(
            deps.project_access_service.add_member(
                project_id, body.user_id, ProjectRole(body.role)
            )
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'")) from exc
    except ProjectMembershipConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.patch(
    "/projects/{project_id}/members/{user_id}",
    response_model=ProjectMemberView,
)
async def update_project_member_endpoint(
    project_id: str,
    user_id: str,
    body: ProjectMemberRolePayload,
    access: ProjectAccess = Depends(require_member_management),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ProjectMemberView:
    try:
        return _member_view(
            deps.project_access_service.update_member(
                project_id, user_id, ProjectRole(body.role)
            )
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'")) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/projects/{project_id}/members/{user_id}")
async def remove_project_member_endpoint(
    project_id: str,
    user_id: str,
    access: ProjectAccess = Depends(require_member_management),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> dict:
    try:
        deps.project_access_service.remove_member(project_id, user_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'")) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"ok": True}


@router.post(
    "/projects/{project_id}/owner-transfer",
    response_model=ProjectMembersResponse,
)
async def transfer_project_ownership_endpoint(
    project_id: str,
    body: OwnershipTransferPayload,
    access: ProjectAccess = Depends(require_owner_transfer),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ProjectMembersResponse:
    try:
        members = deps.project_access_service.transfer_ownership(
            project_id, access.user_id, body.new_owner_user_id
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'")) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return ProjectMembersResponse(items=[_member_view(member) for member in members])






