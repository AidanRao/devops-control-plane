from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from sqlalchemy import text
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from dishka.integrations.fastapi import setup_dishka

from .config import settings
from .api import routes as api_routes
from .api import auth_routes
from .api import webhook_routes
from .db import SessionLocal, init_database
from .deployments.redis_store import BuildNumberStore
from .deployments.repositories import PostgresServiceRepository
from .image_builds.services import ImageBuildService
from .application import container
from .tasks.service import TaskService
from .api.dependencies import create_api_dependencies
from .services.sso_auth import auth_login_url, get_current_user, require_sso_config, require_sso_user
from .tasks.service import TaskSubmissionError
from .ws import routes as ws_routes


app = FastAPI(title="DevOps Server")
setup_dishka(container=container, app=app)
app.state.api_dependencies = create_api_dependencies(container)


@app.exception_handler(TaskSubmissionError)
async def task_submission_exception_handler(request: Request, exc: TaskSubmissionError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.on_event("startup")
async def startup() -> None:
    init_database()


@app.on_event("shutdown")
async def shutdown() -> None:
    container.close()


@app.get("/health")
async def health() -> dict:
    """存活探针。"""

    return {"status": "ok"}


@app.get("/ready")
async def ready() -> dict:
    """就绪探针"""
    try:
        with SessionLocal() as session:
            session.execute(text("SELECT 1"))
        from .celery_app import celery_app
        with celery_app.connection_for_read() as connection:
            connection.ensure_connection(max_retries=1)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="dependencies are not ready") from exc
    return {"status": "ready"}


# SSO 登录/回调/登出与当前登录用户查询。
app.include_router(auth_routes.router)

# REST API 前缀 /api
app.include_router(
    webhook_routes.create_github_webhook_router(
        container.get(ImageBuildService),
        container.get(PostgresServiceRepository),
        container.get(BuildNumberStore),
        container.get(TaskService),
    ),
    prefix="/api",
)
app.include_router(api_routes.router, prefix="/api", dependencies=[Depends(require_sso_user)])

# Agent and browser terminal WebSockets stay in the API process. The Celery
# worker exchanges commands with these connections through PostgreSQL.
app.include_router(ws_routes.router)

# 静态资源与管理 UI
app.mount("/static", StaticFiles(directory="app/static"), name="static")


PUBLIC_UI_PATHS = {"error"}


@app.get("/ui", include_in_schema=False)
@app.get("/ui/", include_in_schema=False)
@app.get("/ui/{path:path}", include_in_schema=False)
async def ui(request: Request, path: str = "") -> Response:
    """服务管理前端页面入口，所有 /ui 子路径都回落到 SPA 的 index.html。"""

    if settings.SSO_AUTH_ENABLED:
        try:
            require_sso_config()
        except Exception as exc:
            return PlainTextResponse(str(getattr(exc, "detail", exc)), status_code=503)

    if path not in PUBLIC_UI_PATHS and get_current_user(request) is None:
        return RedirectResponse(auth_login_url(request), status_code=303)

    return FileResponse("app/static/index.html", media_type="text/html")


def get_app() -> FastAPI:
    """uvicorn 可选的工厂方法。"""

    return app
