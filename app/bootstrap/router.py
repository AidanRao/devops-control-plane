from fastapi import APIRouter

from ..modules.agents.router import router as agent_router
from ..modules.container_runtime.router import router as runtime_router
from ..modules.deployments.router import router as deployment_router
from ..modules.deployment_creation.router import router as deployment_creation_router
from ..modules.deliveries.router import router as delivery_router
from ..modules.image_builds.github_router import router as github_router
from ..modules.image_builds.router import router as image_build_router
from ..modules.image_registries.router import router as image_registry_router
from ..modules.projects.router import router as project_router
from ..modules.services.router import router as service_router
from ..modules.workflows.router import router as workflow_router


api_router = APIRouter()
api_router.include_router(github_router)
api_router.include_router(workflow_router)
api_router.include_router(project_router)
api_router.include_router(image_registry_router)
api_router.include_router(service_router)
api_router.include_router(runtime_router)
api_router.include_router(deployment_router)
api_router.include_router(deployment_creation_router)
api_router.include_router(delivery_router)
api_router.include_router(image_build_router)
api_router.include_router(agent_router)
