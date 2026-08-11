from fastapi import Depends
from ..projects.access import ProjectAccess, require_project_read, require_project_write
from .dependencies import (
    ServiceDependencies as ApiDependencies,
    get_service_dependencies as get_api_dependencies,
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
    _service_environment_view,
    _service_view,
)

router = APIRouter()

@router.get("/projects/{project_id}/services", response_model=ServicesResponse)
async def list_services_endpoint(project_id: str,
    access: ProjectAccess = Depends(require_project_read),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ServicesResponse:
    try:
        services = deps.service_service.list_services(project_id)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return ServicesResponse(items=[_service_view(item) for item in services])


@router.post("/projects/{project_id}/services", response_model=ServiceView)
async def create_service_endpoint(project_id: str, body: ServiceCreatePayload,
    access: ProjectAccess = Depends(require_project_write),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ServiceView:
    try:
        return _service_view(
            deps.service_service.create_service(
                project_id=project_id,
                **body.model_dump(),
            )
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post("/projects/{project_id}/services/compose/parse", response_model=ComposeServiceDraft)
async def parse_compose_service_config_endpoint(
    project_id: str,
    body: ComposeServiceConfigRequest,
    access: ProjectAccess = Depends(require_project_read),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ComposeServiceDraft:
    if deps.service_service.project_repository.get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="project not found")
    try:
        return ComposeServiceDraft(
            **parse_compose_service_config(body.content, deps.service_service.image_registry_service)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.get("/projects/{project_id}/services/{service_id}", response_model=ServiceView)
async def get_service_endpoint(project_id: str, service_id: str,
    access: ProjectAccess = Depends(require_project_read),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ServiceView:
    service = deps.service_service.get_service(project_id, service_id)
    if service is None:
        raise HTTPException(status_code=404, detail="service not found")
    return _service_view(service)


@router.put("/projects/{project_id}/services/{service_id}", response_model=ServiceView)
async def update_service_endpoint(project_id: str, service_id: str, body: ServiceDefinitionPayload,
    access: ProjectAccess = Depends(require_project_write),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ServiceView:
    try:
        return _service_view(
            deps.service_service.update_service(
                project_id,
                service_id,
                **body.model_dump(),
            )
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.delete("/projects/{project_id}/services/{service_id}")
async def delete_service_endpoint(project_id: str, service_id: str,
    access: ProjectAccess = Depends(require_project_write),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> dict:
    if not deps.service_service.delete_service(project_id, service_id):
        raise HTTPException(status_code=404, detail="service not found")
    return {"ok": True}


@router.post(
    "/projects/{project_id}/services/{service_id}/environments",
    response_model=ServiceEnvironmentView,
)
async def create_service_environment_endpoint(
    project_id: str,
    service_id: str,
    body: CreateServiceEnvironmentPayload,
    access: ProjectAccess = Depends(require_project_write),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ServiceEnvironmentView:
    try:
        return _service_environment_view(
            deps.service_service.create_environment(
                project_id,
                service_id,
                body.environment_name,
                agent_id=body.agent_id,
                import_variables_from_environment_name=body.import_variables_from_environment_name,
            )
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.put(
    "/projects/{project_id}/services/{service_id}/environments/{name}",
    response_model=ServiceEnvironmentView,
)
async def update_service_environment_endpoint(
    project_id: str,
    service_id: str,
    name: str,
    body: ServiceEnvironmentPayload,
    access: ProjectAccess = Depends(require_project_write),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ServiceEnvironmentView:
    try:
        return _service_environment_view(
            deps.service_service.update_environment(
                project_id,
                service_id,
                name,
                **body.model_dump(),
            )
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.delete("/projects/{project_id}/services/{service_id}/environments/{name}")
async def delete_service_environment_endpoint(project_id: str, service_id: str, name: str,
    access: ProjectAccess = Depends(require_project_write),
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> dict:
    try:
        if not deps.service_service.delete_environment(project_id, service_id, name):
            raise HTTPException(status_code=404, detail="service environment not found")
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return {"ok": True}



