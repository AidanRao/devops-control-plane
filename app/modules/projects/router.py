from fastapi import Depends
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
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ProjectsResponse:
    return ProjectsResponse(items=[_project_view(item) for item in deps.project_service.list_projects()])


@router.post("/projects", response_model=ProjectView)
async def create_project_endpoint(body: ProjectPayload,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ProjectView:
    try:
        return _project_view(deps.project_service.create_project(body.name, body.description))
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.get("/projects/{project_id}", response_model=ProjectView)
async def get_project_endpoint(project_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ProjectView:
    project = deps.project_service.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="project not found")
    return _project_view(project)


@router.put("/projects/{project_id}", response_model=ProjectView)
async def update_project_endpoint(project_id: str, body: ProjectPayload,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ProjectView:
    try:
        return _project_view(
            deps.project_service.update_project(
                project_id,
                name=body.name,
                description=body.description,
            )
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.delete("/projects/{project_id}")
async def delete_project_endpoint(project_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> dict:
    if not deps.project_service.delete_project(project_id):
        raise HTTPException(status_code=404, detail="project not found")
    return {"ok": True}


@router.get("/projects/{project_id}/environments", response_model=ProjectEnvironmentsResponse)
async def list_project_environments_endpoint(project_id: str,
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
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ProjectNetworksResponse:
    try:
        result = deps.project_network_service.create_network(
            project_id,
            body.name,
            body.docker_name or None,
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
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ProjectNetworkView:
    try:
        return _project_network_view(
            deps.project_network_service.update_network(
                project_id,
                network_id,
                body.name,
                body.docker_name,
            )
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.delete("/projects/{project_id}/networks/{network_id}")
async def delete_project_network_endpoint(project_id: str, network_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> dict:
    try:
        if not deps.project_network_service.delete_network(project_id, network_id):
            raise HTTPException(status_code=404, detail="project network not found")
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return {"ok": True}








