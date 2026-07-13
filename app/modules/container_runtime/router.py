from fastapi import Depends
from .dependencies import (
    ContainerRuntimeDependencies as ApiDependencies,
    get_container_runtime_dependencies as get_api_dependencies,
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

@router.get(
    "/projects/{project_id}/services/{service_id}/container",
    response_model=ContainerStatusView,
)
async def get_container_status_endpoint(
    project_id: str,
    service_id: str,
    env: str | None = None,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ContainerStatusView:
    try:
        return _container_status_view(
            await deps.container_runtime_service.get_status(project_id, service_id, env)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.get(
    "/projects/{project_id}/services/{service_id}/container/resources/history",
    response_model=ContainerResourceHistoryView,
)
async def get_container_resource_history_endpoint(
    project_id: str,
    service_id: str,
    env: str | None = None,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ContainerResourceHistoryView:
    try:
        return _container_resource_history_view(
            await deps.container_runtime_service.get_resource_history(project_id, service_id, env)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.get(
    "/projects/{project_id}/services/{service_id}/container/logs",
    response_model=ContainerLogsView,
)
async def get_container_logs_endpoint(
    project_id: str,
    service_id: str,
    env: str | None = None,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ContainerLogsView:
    try:
        return _container_logs_view(
            await deps.container_runtime_service.get_logs(project_id, service_id, env)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post(
    "/projects/{project_id}/services/{service_id}/container/stop",
    response_model=ContainerActionResponse,
)
async def stop_container_endpoint(
    project_id: str,
    service_id: str,
    env: str | None = None,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ContainerActionResponse:
    try:
        return _container_action_response(
            await deps.container_runtime_service.stop(project_id, service_id, env)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post(
    "/projects/{project_id}/services/{service_id}/container/start",
    response_model=ContainerActionResponse,
)
async def start_container_endpoint(
    project_id: str,
    service_id: str,
    env: str | None = None,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ContainerActionResponse:
    try:
        return _container_action_response(
            await deps.container_runtime_service.start(project_id, service_id, env)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post(
    "/projects/{project_id}/services/{service_id}/container/restart",
    response_model=ContainerActionResponse,
)
async def restart_container_endpoint(
    project_id: str,
    service_id: str,
    env: str | None = None,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ContainerActionResponse:
    try:
        return _container_action_response(
            await deps.container_runtime_service.restart(project_id, service_id, env)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post(
    "/projects/{project_id}/services/{service_id}/container/delete",
    response_model=ContainerActionResponse,
)
async def delete_container_endpoint(
    project_id: str,
    service_id: str,
    env: str | None = None,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ContainerActionResponse:
    try:
        return _container_action_response(
            await deps.container_runtime_service.delete(project_id, service_id, env)
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)








