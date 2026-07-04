from __future__ import annotations

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .api import routes as api_routes
from .api import auth_routes
from .api import webhook_routes
from .db import init_database
from .deployments import (
    build_number_store,
    container_runtime_service,
    image_build_service,
    image_registry_sync_scheduler,
    service_repository,
)
from .services.sso_auth import auth_login_url, get_current_user, require_sso_config, require_sso_user
from .ws import routes as ws_routes


app = FastAPI(title="DevOps Server")


@app.on_event("startup")
async def startup() -> None:
    init_database()
    container_runtime_service.start_resource_history_sampler()
    image_registry_sync_scheduler.start()


@app.on_event("shutdown")
async def shutdown() -> None:
    await container_runtime_service.stop_resource_history_sampler()
    await image_registry_sync_scheduler.stop()


@app.get("/health")
async def health() -> dict:
    """存活探针。"""

    return {"status": "ok"}


@app.get("/ready")
async def ready() -> dict:
    """就绪探针"""

    return {"status": "ready"}


# SSO 登录/回调/登出与当前登录用户查询。
app.include_router(auth_routes.router)

# REST API 前缀 /api
app.include_router(
    webhook_routes.create_github_webhook_router(
        image_build_service,
        service_repository,
        build_number_store,
    ),
    prefix="/api",
)
app.include_router(api_routes.router, prefix="/api", dependencies=[Depends(require_sso_user)])

# WebSocket 路由，直接挂在根路径下，路径为 /ws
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
