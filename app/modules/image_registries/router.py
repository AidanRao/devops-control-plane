from fastapi import Depends
from .dependencies import (
    ImageRegistryDependencies as ApiDependencies,
    get_image_registry_dependencies as get_api_dependencies,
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

@router.get("/image-registries", response_model=ImageRegistriesResponse)
async def list_image_registries_endpoint(
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ImageRegistriesResponse:
    return ImageRegistriesResponse(
        items=[_image_registry_view(item) for item in deps.image_registry_service.list_registries()]
    )


@router.post("/image-registries", response_model=ImageRegistryView)
async def create_image_registry_endpoint(body: ImageRegistryPayload,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ImageRegistryView:
    try:
        return _image_registry_view(deps.image_registry_service.create_registry(**body.model_dump()))
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.put("/image-registries/{registry_id}", response_model=ImageRegistryView)
async def update_image_registry_endpoint(
    registry_id: str,
    body: ImageRegistryPayload,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ImageRegistryView:
    try:
        return _image_registry_view(
            deps.image_registry_service.update_registry(registry_id, **body.model_dump())
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.get("/image-registry-catalog", response_model=ImageRegistryCatalogResponse)
async def get_image_registry_catalog_endpoint(
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ImageRegistryCatalogResponse:
    return _image_registry_catalog_response(deps.image_registry_service.get_catalog())


@router.post("/image-namespaces", response_model=ImageNamespaceView)
async def create_image_namespace_endpoint(
    body: ImageNamespacePayload,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ImageNamespaceView:
    try:
        return _image_namespace_view(
            deps.image_registry_service.create_namespace(**body.model_dump()),
        )
    except RegistryClientError as exc:
        raise _map_registry_client_error(exc)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.put("/image-namespaces/{namespace_id}", response_model=ImageNamespaceView)
async def update_image_namespace_endpoint(
    namespace_id: str,
    body: ImageNamespacePayload,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ImageNamespaceView:
    try:
        namespace = deps.image_registry_service.update_namespace(
            namespace_id,
            **body.model_dump(),
        )
        return _image_namespace_view(
            namespace,
            deps.image_registry_service.count_repositories(namespace.id),
        )
    except RegistryClientError as exc:
        raise _map_registry_client_error(exc)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.delete("/image-namespaces/{namespace_id}")
async def delete_image_namespace_endpoint(namespace_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> dict:
    try:
        deps.image_registry_service.delete_namespace(namespace_id)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return {"ok": True}


@router.post(
    "/image-namespaces/{namespace_id}/sync-repositories",
    response_model=NamespaceRepositorySyncResponse,
)
async def sync_namespace_image_repositories_endpoint(
    namespace_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> NamespaceRepositorySyncResponse:
    try:
        result = deps.image_registry_service.sync_namespace_repositories(namespace_id)
        return NamespaceRepositorySyncResponse(
            items=[_image_repository_view(item) for item in result.repositories],
            created_count=result.created_count,
            existing_count=result.existing_count,
        )
    except RegistryClientError as exc:
        raise _map_registry_client_error(exc)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.get("/image-repositories", response_model=ImageRepositoriesResponse)
async def list_image_repositories_endpoint(
    registry_id: str | None = None,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ImageRepositoriesResponse:
    try:
        return ImageRepositoriesResponse(
            items=[
                _image_repository_view(item)
                for item in deps.image_registry_service.list_repositories(registry_id)
            ]
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post("/image-repositories", response_model=ImageRepositoryView)
async def create_image_repository_endpoint(
    body: ImageRepositoryPayload,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ImageRepositoryView:
    try:
        return _image_repository_view(
            deps.image_registry_service.create_repository(**body.model_dump())
        )
    except RegistryClientError as exc:
        raise _map_registry_client_error(exc)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post(
    "/image-repositories/check-remote",
    response_model=RemoteRepositoryCheckResponse,
)
async def check_remote_image_repository_endpoint(
    body: ImageRepositoryPayload,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> RemoteRepositoryCheckResponse:
    try:
        return RemoteRepositoryCheckResponse(
            exists=deps.image_registry_service.remote_repository_exists(
                body.namespace_id,
                body.name,
            )
        )
    except RegistryClientError as exc:
        raise _map_registry_client_error(exc)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post("/image-repositories/create-remote")
async def create_remote_image_repository_endpoint(
    body: ImageRepositoryPayload,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> dict:
    try:
        deps.image_registry_service.create_remote_repository(body.namespace_id, body.name)
    except RegistryClientError as exc:
        raise _map_registry_client_error(exc)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return {"ok": True}


@router.get(
    "/image-repositories/{repository_id}",
    response_model=ImageRepositoryDetailView,
)
async def get_image_repository_endpoint(
    repository_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ImageRepositoryDetailView:
    try:
        detail = deps.image_registry_service.get_repository_detail(repository_id)
        return _image_repository_detail_view(
            detail,
            deps.image_registry_service.count_repositories(detail.namespace.id),
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.put("/image-repositories/{repository_id}", response_model=ImageRepositoryView)
async def update_image_repository_endpoint(
    repository_id: str,
    body: ImageRepositoryPayload,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ImageRepositoryView:
    try:
        return _image_repository_view(
            deps.image_registry_service.update_repository(repository_id, **body.model_dump())
        )
    except RegistryClientError as exc:
        raise _map_registry_client_error(exc)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.delete("/image-repositories/{repository_id}")
async def delete_image_repository_endpoint(repository_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> dict:
    try:
        deps.image_registry_service.delete_repository(repository_id)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return {"ok": True}


@router.post("/image-repositories/{repository_id}/delete-remote")
async def delete_remote_image_repository_endpoint(repository_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> dict:
    try:
        deps.image_registry_service.delete_remote_repository(repository_id)
    except RegistryClientError as exc:
        raise _map_registry_client_error(exc)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)
    return {"ok": True}


@router.get(
    "/image-repositories/{repository_id}/tags",
    response_model=ImageTagsResponse,
)
async def list_image_tags_endpoint(repository_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ImageTagsResponse:
    try:
        return ImageTagsResponse(
            items=[
                _image_tag_view(item)
                for item in deps.image_registry_service.list_tags(repository_id)
            ]
        )
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)


@router.post(
    "/image-repositories/{repository_id}/sync-tags",
    response_model=ImageTagsResponse,
)
async def sync_image_tags_endpoint(repository_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ImageTagsResponse:
    try:
        return ImageTagsResponse(
            items=[
                _image_tag_view(item)
                for item in deps.image_registry_service.sync_tags(repository_id)
            ]
        )
    except RegistryClientError as exc:
        raise _map_registry_client_error(exc)
    except (KeyError, ValueError) as exc:
        raise _map_domain_error(exc)







