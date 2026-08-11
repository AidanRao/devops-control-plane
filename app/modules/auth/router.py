from __future__ import annotations

import hmac
import logging
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse, Response

from ...core.config import settings
from .service import (
    AuthenticatedUser,
    assert_user_allowed,
    auth_login_url,
    create_state,
    delete_session_cookie,
    delete_state_cookie,
    exchange_code_for_user,
    get_current_user,
    pop_state_cookie,
    require_sso_config,
    require_sso_user,
    require_current_user,
    resolve_redirect_uri,
    set_session_cookie,
    set_state_cookie,
    sso_authorize_url,
    sso_logout_url,
)
from ..users.domain import User
from ..users.service import UserService


router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/auth/sso/login", include_in_schema=False)
async def sso_login(
    request: Request,
    next_path: str = Query("/", alias="next"),
) -> Response:
    try:
        require_sso_config()
    except HTTPException as exc:
        return _browser_error_redirect("sso_config_error", exc.status_code)

    current_user = get_current_user(request)
    if current_user is not None:
        return RedirectResponse(_safe_next_path(next_path), status_code=status.HTTP_303_SEE_OTHER)

    state = create_state(_safe_next_path(next_path))
    response = RedirectResponse(
        sso_authorize_url(state.state, resolve_redirect_uri(request)),
        status_code=status.HTTP_303_SEE_OTHER,
    )
    set_state_cookie(response, state)
    return response


@router.get("/auth/sso/callback", name="sso_callback", include_in_schema=False)
async def sso_callback(
    request: Request,
    code: str = "",
    state: str = "",
) -> Response:
    response = RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)
    expected_state = pop_state_cookie(request, response)

    if expected_state is None or not state or not hmac.compare_digest(expected_state.state, state):
        return _state_error("sso_invalid_state", status.HTTP_400_BAD_REQUEST)
    if not code:
        return _state_error("sso_missing_code", status.HTTP_400_BAD_REQUEST)

    try:
        redirect_uri = resolve_redirect_uri(request)
        user = await exchange_code_for_user(code, redirect_uri)
    except HTTPException as exc:
        logger.warning(
            "SSO exchange failed status=%s detail=%s redirect_uri=%s",
            exc.status_code,
            exc.detail,
            redirect_uri,
        )
        return _state_error("sso_exchange_failed", exc.status_code)

    try:
        assert_user_allowed(user)
    except HTTPException as exc:
        if exc.status_code == status.HTTP_403_FORBIDDEN:
            return _access_denied_redirect(user)
        return _state_error(str(exc.detail), exc.status_code)

    try:
        request.app.state.container.get(UserService).sync_login(user)
    except Exception:
        logger.exception("Failed to synchronize SSO user")
        return _state_error("user_sync_failed", status.HTTP_503_SERVICE_UNAVAILABLE)

    response.headers["location"] = expected_state.next_path
    set_session_cookie(response, user)
    return response


@router.api_route("/auth/sso/logout", methods=["GET", "POST"], include_in_schema=False)
async def sso_logout() -> Response:
    return _clear_local_auth_response()


@router.get("/api/auth/me")
async def auth_me(user: User = Depends(require_current_user)) -> dict:
    return {
        "id": user.id,
        "sso_user_id": user.sso_user_id,
        "email": user.email,
        "username": user.username,
        "avatar_url": user.avatar_url,
    }


@router.get("/api/auth/login-url")
async def login_url(request: Request) -> dict:
    return {"login_url": auth_login_url(request, "/")}


@router.get("/api/auth/sso-logout")
async def sso_logout_config(request: Request) -> dict:
    return {
        "logout_url": sso_logout_url(),
        "redirect_url": _public_url(request, "/"),
    }


def _safe_next_path(value: str) -> str:
    if not value.startswith("/") or value.startswith("//") or "\\" in value:
        return "/"
    return value


def _state_error(code: str, status_code: int) -> RedirectResponse:
    response = _browser_error_redirect(code, status_code)
    delete_state_cookie(response)
    return response


def _clear_local_auth_response() -> Response:
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    delete_session_cookie(response)
    delete_state_cookie(response)
    return response


def _access_denied_redirect(user: AuthenticatedUser) -> RedirectResponse:
    response = _browser_error_redirect(
        "sso_access_denied",
        status.HTTP_403_FORBIDDEN,
        user_id=user.sso_user_id,
        username=user.username,
        email=user.email,
        avatar_url=user.avatar_url,
    )
    delete_state_cookie(response)
    delete_session_cookie(response)
    return response


def _browser_error_redirect(
    code: str,
    status_code: int,
    **context: str | None,
) -> RedirectResponse:
    query = {
        "code": code,
        "status": str(status_code),
        **{key: value for key, value in context.items() if value},
    }
    return RedirectResponse(
        f"/error?{urlencode(query)}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


def _public_url(request: Request, path: str) -> str:
    base_url = settings.APP_PUBLIC_BASE_URL or str(request.base_url).rstrip("/")
    return f"{base_url}{path}"
