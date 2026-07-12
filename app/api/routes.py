from fastapi import APIRouter

from .github_app_routes import router as github_app_routes_router
from .task_routes import router as task_routes_router
from .project_routes import router as project_routes_router
from .image_registry_routes import router as image_registry_routes_router
from .service_routes import router as service_routes_router
from .runtime_routes import router as runtime_routes_router
from .deployment_routes import router as deployment_routes_router
from .agent_routes import router as agent_routes_router

router = APIRouter()
router.include_router(github_app_routes_router)
router.include_router(task_routes_router)
router.include_router(project_routes_router)
router.include_router(image_registry_routes_router)
router.include_router(service_routes_router)
router.include_router(runtime_routes_router)
router.include_router(deployment_routes_router)
router.include_router(agent_routes_router)
