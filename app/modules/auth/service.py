from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import secrets
import time
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request as UrlRequest
from urllib.request import urlopen

from fastapi import Depends, HTTPException, Request, Response, status

from ...core.config import settings


logger = logging.getLogger(__name__)
_SENSITIVE_RESPONSE_KEYS = {
    "access_token",
    "authorization",
    "client_secret",
    "id_token",
    "refresh_token",
    "token",
}


@dataclass(frozen=True)
class AuthenticatedUser:
    sso_user_id: str
    email: str | None = None
    username: str | None = None
    avatar_url: str | None = None


@dataclass(frozen=True)
class SsoState:
    state: str
    next_path: str


def require_sso_config() -> None:
    missing = []
    if not settings.SSO_CLIENT_ID:
        missing.append("SSO_CLIENT_ID")
    if not settings.SSO_CLIENT_SECRET:
        missing.append("SSO_CLIENT_SECRET")
    if not _cookie_secret():
        missing.append("SSO_SESSION_SECRET")
    if not settings.SSO_ALLOWED_USER_IDS:
        missing.append("SSO_ALLOWED_USER_IDS")
    if missing:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"SSO auth is enabled but missing config: {', '.join(missing)}",
        )


def auth_login_url(request: Request, next_path: str | None = None) -> str:
    target = next_path or _request_next_path(request)
    query = urlencode({"next": _safe_next_path(target)})
    return f"/auth/sso/login?{query}"


async def require_sso_user(request: Request) -> AuthenticatedUser:
    if not settings.SSO_AUTH_ENABLED:
        return AuthenticatedUser(sso_user_id="local-dev", username="local-dev")

    require_sso_config()
    user = get_current_user(request)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "message": "not authenticated",
                "login_url": auth_login_url(request),
            },
        )
    return user


async def require_current_user(
    request: Request,
    identity: AuthenticatedUser = Depends(require_sso_user),
):
    from ..users.service import UserService

    service: UserService = request.app.state.container.get(UserService)
    return service.resolve_identity(identity)


def get_current_user(request: Request) -> AuthenticatedUser | None:
    if not settings.SSO_AUTH_ENABLED:
        return AuthenticatedUser(sso_user_id="local-dev", username="local-dev")

    token = request.cookies.get(settings.SSO_SESSION_COOKIE_NAME)
    data = _decode_signed_payload(token) if token else None
    if not data:
        return None

    sso_user_id = str(data.get("sso_user_id") or "")
    if not sso_user_id or sso_user_id not in settings.SSO_ALLOWED_USER_IDS:
        return None

    return AuthenticatedUser(
        sso_user_id=sso_user_id,
        email=_optional_string(data.get("email")),
        username=_optional_string(data.get("username")),
        avatar_url=_optional_string(data.get("avatar_url")),
    )


def create_state(next_path: str = "/") -> SsoState:
    return SsoState(state=secrets.token_urlsafe(32), next_path=_safe_next_path(next_path))


def set_state_cookie(response: Response, state: SsoState) -> None:
    _set_signed_cookie(
        response=response,
        name=settings.SSO_STATE_COOKIE_NAME,
        payload={"state": state.state, "next": _safe_next_path(state.next_path)},
        max_age=settings.SSO_STATE_TTL_SECONDS,
    )


def pop_state_cookie(request: Request, response: Response) -> SsoState | None:
    token = request.cookies.get(settings.SSO_STATE_COOKIE_NAME)
    delete_state_cookie(response)
    data = _decode_signed_payload(token) if token else None
    if not data:
        return None
    state = str(data.get("state") or "")
    if not state:
        return None
    return SsoState(state=state, next_path=_safe_next_path(str(data.get("next") or "/")))


def set_session_cookie(response: Response, user: AuthenticatedUser) -> None:
    _set_signed_cookie(
        response=response,
        name=settings.SSO_SESSION_COOKIE_NAME,
        payload={
            "sso_user_id": user.sso_user_id,
            "email": user.email,
            "username": user.username,
            "avatar_url": user.avatar_url,
        },
        max_age=settings.SSO_SESSION_TTL_SECONDS,
    )


def delete_session_cookie(response: Response) -> None:
    response.delete_cookie(settings.SSO_SESSION_COOKIE_NAME, path="/")


def delete_state_cookie(response: Response) -> None:
    response.delete_cookie(settings.SSO_STATE_COOKIE_NAME, path="/")


def sso_authorize_url(state: str, redirect_uri: str) -> str:
    query = urlencode(
        {
            "response_type": "code",
            "client_id": settings.SSO_CLIENT_ID,
            "redirect_uri": redirect_uri,
            "state": state,
        }
    )
    return f"{settings.SSO_BASE_URL}/oauth/authorize?{query}"


def sso_logout_url() -> str:
    return f"{settings.SSO_BASE_URL}/api/auth/logout"


async def exchange_code_for_user(code: str, redirect_uri: str) -> AuthenticatedUser:
    user = await asyncio.to_thread(_exchange_code_for_user_sync, code, redirect_uri)
    sso_user_id = str(user.get("id") or "")
    if not sso_user_id:
        logger.warning("SSO userinfo response missing id")
        raise HTTPException(status_code=502, detail="SSO userinfo missing id")

    return AuthenticatedUser(
        sso_user_id=sso_user_id,
        email=_optional_string(user.get("email")),
        username=_optional_string(user.get("username")),
        avatar_url=_optional_string(user.get("avatar_url")),
    )


def _exchange_code_for_user_sync(code: str, redirect_uri: str) -> dict[str, Any]:
    basic_token = _basic_auth_token(settings.SSO_CLIENT_ID, settings.SSO_CLIENT_SECRET)
    token = _request_json(
        f"{settings.SSO_BASE_URL}/oauth/token",
        method="POST",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
        },
        headers={
            "Authorization": f"Basic {basic_token}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    access_token = token.get("access_token")
    if not isinstance(access_token, str) or not access_token:
        logger.warning("SSO token response missing access_token")
        raise HTTPException(status_code=502, detail="SSO token response missing access_token")

    return _request_json(
        f"{settings.SSO_BASE_URL}/oauth/userinfo",
        method="GET",
        headers={"Authorization": f"Bearer {access_token}"},
    )


def _request_json(
    url: str,
    *,
    method: str,
    headers: dict[str, str],
    data: dict[str, str] | None = None,
) -> dict[str, Any]:
    body = urlencode(data).encode("utf-8") if data is not None else None
    request = UrlRequest(url, data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=10) as response:
            payload = response.read()
    except HTTPError as exc:
        logger.warning(
            "SSO request failed endpoint=%s status=%s reason=%s body=%s",
            _sso_endpoint(url),
            exc.code,
            exc.reason,
            _response_excerpt(exc),
        )
        raise HTTPException(status_code=502, detail=f"SSO request failed: {exc.code}") from exc
    except URLError as exc:
        logger.warning(
            "SSO request failed endpoint=%s reason=%s",
            _sso_endpoint(url),
            exc.reason,
        )
        raise HTTPException(status_code=502, detail="SSO request failed") from exc

    try:
        parsed = json.loads(payload)
    except json.JSONDecodeError as exc:
        logger.warning("SSO response is not valid JSON endpoint=%s", _sso_endpoint(url))
        raise HTTPException(status_code=502, detail="SSO response is not valid JSON") from exc

    if not isinstance(parsed, dict):
        logger.warning("SSO response must be an object endpoint=%s", _sso_endpoint(url))
        raise HTTPException(status_code=502, detail="SSO response must be an object")
    return parsed


def assert_user_allowed(user: AuthenticatedUser) -> None:
    if user.sso_user_id not in settings.SSO_ALLOWED_USER_IDS:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="user is not allowed")


def resolve_redirect_uri(request: Request) -> str:
    if settings.SSO_REDIRECT_URI:
        return settings.SSO_REDIRECT_URI
    return str(request.url_for("sso_callback"))


def _sso_endpoint(url: str) -> str:
    parsed = urlparse(url)
    return parsed.path or url


def _basic_auth_token(client_id: str, client_secret: str) -> str:
    return base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode("ascii")


def _response_excerpt(exc: HTTPError, max_chars: int = 500) -> str:
    try:
        raw = exc.read(4096)
    except Exception:
        return ""
    if not raw:
        return ""

    text = raw.decode("utf-8", errors="replace")
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        excerpt = text
    else:
        excerpt = json.dumps(_redact_response(parsed), ensure_ascii=False, sort_keys=True)

    if len(excerpt) > max_chars:
        return f"{excerpt[:max_chars]}..."
    return excerpt


def _redact_response(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: "[redacted]" if key.lower() in _SENSITIVE_RESPONSE_KEYS else _redact_response(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_response(item) for item in value]
    return value


def _set_signed_cookie(response: Response, name: str, payload: dict[str, Any], max_age: int) -> None:
    token = _encode_signed_payload({**payload, "exp": int(time.time()) + max_age})
    response.set_cookie(
        key=name,
        value=token,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        path="/",
    )


def _encode_signed_payload(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    body = _b64encode(raw)
    signature = _sign(body.encode("ascii"))
    return f"{body}.{signature}"


def _decode_signed_payload(token: str | None) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    body, signature = token.rsplit(".", 1)
    expected = _sign(body.encode("ascii"))
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        data = json.loads(_b64decode(body))
    except (ValueError, json.JSONDecodeError):
        return None
    exp = data.get("exp")
    if not isinstance(exp, int) or exp < int(time.time()):
        return None
    return data


def _sign(data: bytes) -> str:
    return _b64encode(hmac.new(_cookie_secret().encode("utf-8"), data, hashlib.sha256).digest())


def _cookie_secret() -> str:
    return settings.SSO_SESSION_SECRET or settings.SSO_CLIENT_SECRET


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(f"{data}{padding}".encode("ascii"))


def _safe_next_path(value: str) -> str:
    if not value.startswith("/") or value.startswith("//") or "\\" in value:
        return "/"
    return value


def _request_next_path(request: Request) -> str:
    path = request.url.path
    if request.url.query:
        path = f"{path}?{request.url.query}"
    return _safe_next_path(path)


def _optional_string(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None
