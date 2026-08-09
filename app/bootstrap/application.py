from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from dishka.integrations.fastapi import setup_dishka

from ..core.config import settings
from ..modules.deliveries import DeliveryService
from ..modules.services.repository import PostgresServiceRepository
from ..modules.auth.router import router as auth_router
from ..modules.image_builds.webhook import create_github_webhook_router
from ..modules.agents.websocket import router as websocket_router
from ..modules.terminal_sessions.websocket import router as terminal_websocket_router
from ..modules.workflows.service import WorkflowLauncher, WorkflowSubmissionError
from ..infrastructure.celery import celery_app
from ..infrastructure.database import SessionLocal
from ..modules.auth.service import (
    auth_login_url,
    get_current_user,
    require_sso_config,
    require_sso_user,
)
from .container import create_application_container
from .lifespan import application_lifespan
from .router import api_router


PUBLIC_APP_PATHS = {"error"}


def create_app() -> FastAPI:
    """Create and fully compose the API application.

    Keeping all framework registration here makes importing a business module
    side-effect free and gives API processes a single composition root.
    """

    container = create_application_container(celery=celery_app)
    app = FastAPI(
        title="DevOps Server",
        lifespan=application_lifespan,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )
    app.state.container = container
    setup_dishka(container=container, app=app)

    @app.exception_handler(WorkflowSubmissionError)
    async def workflow_submission_exception_handler(
        request: Request, exc: WorkflowSubmissionError
    ) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok"}

    @app.get("/ready")
    async def ready() -> dict:
        try:
            with SessionLocal() as session:
                session.execute(text("SELECT 1"))
            with celery_app.connection_for_read() as connection:
                connection.ensure_connection(max_retries=1)
        except Exception as exc:
            raise HTTPException(
                status_code=503, detail="dependencies are not ready"
            ) from exc
        return {"status": "ready"}

    app.include_router(auth_router)
    app.include_router(
        create_github_webhook_router(
            container.get(DeliveryService),
            container.get(PostgresServiceRepository),
            container.get(WorkflowLauncher),
        ),
        prefix="/api",
    )
    app.include_router(
        api_router,
        prefix="/api",
        dependencies=[Depends(require_sso_user)],
    )
    app.include_router(websocket_router)
    app.include_router(terminal_websocket_router)
    app.mount("/static", StaticFiles(directory="app/static"), name="static")

    @app.get("/docs", include_in_schema=False)
    async def documentation_index() -> RedirectResponse:
        return RedirectResponse("/docs/", status_code=308)

    app.mount(
        "/docs",
        StaticFiles(directory="app/documentation", html=True, check_dir=False),
        name="documentation",
    )

    @app.get("/ui", include_in_schema=False)
    @app.get("/ui/", include_in_schema=False)
    @app.get("/ui/{path:path}", include_in_schema=False)
    async def legacy_ui(path: str = "") -> Response:
        raise HTTPException(status_code=404, detail="Not Found")

    @app.get("/", include_in_schema=False)
    @app.get("/{path:path}", include_in_schema=False)
    async def ui(request: Request, path: str = "") -> Response:
        if settings.SSO_AUTH_ENABLED:
            try:
                require_sso_config()
            except Exception as exc:
                return PlainTextResponse(
                    str(getattr(exc, "detail", exc)), status_code=503
                )
        if path not in PUBLIC_APP_PATHS and get_current_user(request) is None:
            return RedirectResponse(auth_login_url(request), status_code=303)
        return FileResponse("app/static/index.html", media_type="text/html")

    return app
