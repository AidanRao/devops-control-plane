from fastapi import Depends
from .dependencies import (
    GitHubDependencies as ApiDependencies,
    get_github_dependencies as get_api_dependencies,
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

def _github_install_state() -> str:
    secret = settings.GITHUB_APP_WEBHOOK_SECRET or settings.SSO_SESSION_SECRET
    if not secret:
        raise HTTPException(status_code=503, detail="GitHub App state secret is not configured")
    value = f"{int(time.time())}.{secrets.token_urlsafe(18)}"
    signature = hmac.new(secret.encode(), value.encode(), hashlib.sha256).hexdigest()
    return f"{value}.{signature}"


def _verify_github_install_state(state: str) -> bool:
    secret = settings.GITHUB_APP_WEBHOOK_SECRET or settings.SSO_SESSION_SECRET
    value, separator, signature = state.rpartition(".")
    if not secret or not separator:
        return False
    expected = hmac.new(secret.encode(), value.encode(), hashlib.sha256).hexdigest()
    try:
        timestamp = int(value.split(".", 1)[0])
    except (TypeError, ValueError):
        return False
    return hmac.compare_digest(signature, expected) and abs(int(time.time()) - timestamp) <= 900


@router.get("/github/app/install-url")
async def github_app_install_url(
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> dict:
    if not settings.GITHUB_APP_SLUG:
        raise HTTPException(status_code=503, detail="GITHUB_APP_SLUG is not configured")
    state = _github_install_state()
    return {
        "url": f"https://github.com/apps/{quote(settings.GITHUB_APP_SLUG)}/installations/new?state={quote(state)}"
    }


@router.get("/github/app/installations")
async def github_app_installations(
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> dict:
    try:
        return {"items": deps.github_app_client.list_installations()}
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/github/app/installations/{installation_id}/repositories")
async def github_app_repositories(installation_id: int,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> dict:
    try:
        return {"items": deps.github_app_client.list_installation_repositories(installation_id)}
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/github/app/callback", response_class=HTMLResponse, include_in_schema=False)
async def github_app_callback(installation_id: int, state: str, setup_action: str = "install",
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> HTMLResponse:
    if not _verify_github_install_state(state):
        raise HTTPException(status_code=400, detail="invalid or expired GitHub App installation state")
    message = json.dumps(
        {
            "type": "devops-control-plane:github-app-installed",
            "installationId": installation_id,
            "setupAction": setup_action,
        }
    ).replace("<", "\\u003c")
    return HTMLResponse(
        "<!doctype html><meta charset='utf-8'><title>GitHub App installed</title>"
        f"<script>if(window.opener){{window.opener.postMessage({message}, window.location.origin);window.close()}}</script>"
        "<p>GitHub App 安装完成，可以关闭此窗口。</p>"
    )








