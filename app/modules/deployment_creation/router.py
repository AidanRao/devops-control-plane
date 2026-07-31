from fastapi import APIRouter, Depends, HTTPException

from ...infrastructure.github import GitHubClientError, GitHubResourceNotFound
from ...infrastructure.registry import RegistryClientError
from .dependencies import (
    DeploymentCreationDependencies,
    get_deployment_creation_dependencies,
)
from .schemas import (
    CreateDeploymentRequest,
    CreateDeploymentResponse,
    DeploymentCreationOptionsResponse,
    GitDeploymentSourceRequest,
    ImageDeploymentSourceRequest,
    ResolveDeploymentCodeReferenceRequest,
    ResolveDeploymentCodeReferenceResponse,
)
from .service import DeploymentCreationConflict


router = APIRouter()


@router.get(
    "/projects/{project_id}/services/{service_id}/deployment-creation-options",
    response_model=DeploymentCreationOptionsResponse,
)
async def deployment_creation_options(
    project_id: str,
    service_id: str,
    deps: DeploymentCreationDependencies = Depends(
        get_deployment_creation_dependencies
    ),
) -> DeploymentCreationOptionsResponse:
    try:
        return DeploymentCreationOptionsResponse(
            **deps.service.options(project_id, service_id)
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'")) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post(
    "/projects/{project_id}/services/{service_id}/deployment-code-reference/resolve",
    response_model=ResolveDeploymentCodeReferenceResponse,
)
async def resolve_deployment_code_reference(
    project_id: str,
    service_id: str,
    body: ResolveDeploymentCodeReferenceRequest,
    deps: DeploymentCreationDependencies = Depends(
        get_deployment_creation_dependencies
    ),
) -> ResolveDeploymentCodeReferenceResponse:
    try:
        return ResolveDeploymentCodeReferenceResponse(
            **await deps.service.resolve(project_id, service_id, body.reference)
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'")) from exc
    except GitHubResourceNotFound as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except GitHubClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post(
    "/projects/{project_id}/services/{service_id}/deployment-requests",
    response_model=CreateDeploymentResponse,
)
async def create_deployment_request(
    project_id: str,
    service_id: str,
    body: CreateDeploymentRequest,
    deps: DeploymentCreationDependencies = Depends(
        get_deployment_creation_dependencies
    ),
) -> CreateDeploymentResponse:
    try:
        if isinstance(body.source, GitDeploymentSourceRequest):
            run = await deps.service.create_git(
                project_id,
                service_id,
                reference_type=body.source.reference_type,
                branch=body.source.branch or "",
                commit_sha=body.source.commit_sha,
                environment_name=body.environment_name,
            )
            task = deps.task_service.submit(
                celery_task_name="devops.run_delivery",
                task_type="delivery",
                resource_type="delivery-run",
                resource_id=run.id,
                payload={
                    "project_id": project_id,
                    "service_id": service_id,
                    "trigger": "manual",
                },
            )
            return CreateDeploymentResponse(
                id=run.targets[0].id,
                taskId=task.id,
                detail_type="delivery",
            )

        assert isinstance(body.source, ImageDeploymentSourceRequest)
        deployment = deps.service.create_image(
            project_id,
            service_id,
            image_tag=body.source.image_tag,
            environment_name=body.environment_name,
        )
        task = deps.task_service.submit(
            celery_task_name="devops.run_deployment",
            task_type="deployment",
            resource_type="deployment",
            resource_id=deployment.id,
            payload={"project_id": project_id, "service_id": service_id},
        )
        return CreateDeploymentResponse(
            id=deployment.id,
            taskId=task.id,
            detail_type="deployment",
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'")) from exc
    except DeploymentCreationConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except GitHubResourceNotFound as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (GitHubClientError, RegistryClientError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
