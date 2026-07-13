from __future__ import annotations

import json
import base64
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

@dataclass(frozen=True)
class GitHubRepositoryCredential:
    clone_url: str
    token: str
    expires_at: str


class GitHubAppCredentialProvider(Protocol):
    def issue_repository_credential(
        self, installation_id: int, repository_id: int, repository_full_name: str
    ) -> GitHubRepositoryCredential:
        ...


class GitHubAppClient:
    """Issues repository-scoped installation tokens; tokens are never persisted."""

    def __init__(self, app_id: str, private_key: str, api_url: str = "https://api.github.com") -> None:
        self.app_id = str(app_id).strip()
        self.private_key = self._normalize_private_key(private_key)
        self.api_url = api_url.rstrip("/")

    def issue_repository_credential(
        self, installation_id: int, repository_id: int, repository_full_name: str
    ) -> GitHubRepositoryCredential:
        if not self.app_id or not self.private_key:
            raise RuntimeError("GitHub App credentials are not configured")
        if installation_id <= 0 or repository_id <= 0 or not repository_full_name:
            raise ValueError("GitHub App repository binding is incomplete")
        app_jwt = self._app_jwt()
        request = urllib.request.Request(
            f"{self.api_url}/app/installations/{installation_id}/access_tokens",
            data=json.dumps(
                {
                    "repository_ids": [repository_id],
                    "permissions": {"contents": "read", "metadata": "read"},
                }
            ).encode(),
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {app_jwt}",
                "Content-Type": "application/json",
                "User-Agent": "devops-control-plane",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                payload = json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")
            raise RuntimeError(f"GitHub App token request failed ({exc.code}): {detail}") from exc
        token = str(payload.get("token") or "")
        if not token:
            raise RuntimeError("GitHub App token response did not contain a token")
        return GitHubRepositoryCredential(
            clone_url=f"https://github.com/{repository_full_name}.git",
            token=token,
            expires_at=str(payload.get("expires_at") or ""),
        )

    def list_installations(self) -> list[dict]:
        payload = self._app_request("GET", "/app/installations")
        return [
            {
                "id": int(item.get("id") or 0),
                "account_login": str((item.get("account") or {}).get("login") or ""),
                "account_type": str((item.get("account") or {}).get("type") or ""),
                "repository_selection": str(item.get("repository_selection") or ""),
            }
            for item in payload
            if item.get("id")
        ]

    def list_installation_repositories(self, installation_id: int) -> list[dict]:
        token_payload = self._app_request(
            "POST",
            f"/app/installations/{installation_id}/access_tokens",
            {"permissions": {"contents": "read", "metadata": "read"}},
        )
        token = str(token_payload.get("token") or "")
        if not token:
            raise RuntimeError("GitHub App token response did not contain a token")
        payload = self._request(
            "GET",
            "/installation/repositories?per_page=100",
            authorization=f"Bearer {token}",
        )
        return [
            {
                "id": int(repo.get("id") or 0),
                "full_name": str(repo.get("full_name") or ""),
                "private": bool(repo.get("private")),
                "default_branch": str(repo.get("default_branch") or "main"),
            }
            for repo in payload.get("repositories", [])
            if repo.get("id") and repo.get("full_name")
        ]

    def _app_request(self, method: str, path: str, body: dict | None = None):
        return self._request(
            method,
            path,
            body,
            authorization=f"Bearer {self._app_jwt()}",
        )

    def _app_jwt(self) -> str:
        if not self.app_id or not self.private_key:
            raise RuntimeError("GitHub App credentials are not configured")
        try:
            import jwt
        except ImportError as exc:
            raise RuntimeError("PyJWT[crypto] is required for GitHub App authentication") from exc
        if not self.private_key.startswith("-----BEGIN") or "PRIVATE KEY-----" not in self.private_key:
            raise RuntimeError(
                "GITHUB_APP_PRIVATE_KEY is not a PEM private key; use the .pem file downloaded from GitHub App settings, not the client secret"
            )
        now = int(time.time())
        try:
            return jwt.encode(
                {"iat": now - 60, "exp": now + 540, "iss": self.app_id},
                self.private_key,
                algorithm="RS256",
            )
        except Exception as exc:
            raise RuntimeError(
                "GITHUB_APP_PRIVATE_KEY could not be parsed; configure the complete GitHub App RSA private key"
            ) from exc

    @staticmethod
    def _normalize_private_key(value: str) -> str:
        text = str(value or "").strip()
        if len(text) >= 2 and text[0] == text[-1] and text[0] in {"'", '"'}:
            text = text[1:-1]
        text = text.replace("\\r\\n", "\n").replace("\\n", "\n").strip()
        if text and "\n" not in text:
            path = Path(text).expanduser()
            if path.is_file():
                text = path.read_text(encoding="utf-8").strip()
            elif not text.startswith("-----BEGIN"):
                try:
                    decoded = base64.b64decode(text, validate=True).decode()
                except (ValueError, UnicodeDecodeError):
                    decoded = ""
                if decoded.lstrip().startswith("-----BEGIN"):
                    text = decoded.strip()
        return text

    def _request(
        self,
        method: str,
        path: str,
        body: dict | None = None,
        *,
        authorization: str,
    ):
        request = urllib.request.Request(
            f"{self.api_url}{path}",
            data=json.dumps(body).encode() if body is not None else None,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": authorization,
                "Content-Type": "application/json",
                "User-Agent": "devops-control-plane",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")
            raise RuntimeError(f"GitHub API request failed ({exc.code}): {detail}") from exc

