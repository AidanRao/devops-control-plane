from __future__ import annotations

import base64
import json
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Protocol
from urllib.parse import quote


@dataclass(frozen=True)
class GitHubRepositoryCredential:
    clone_url: str
    token: str
    expires_at: str


@dataclass(frozen=True)
class GitHubRepositoryBranch:
    name: str
    commit_sha: str


class GitHubAppCredentialProvider(Protocol):
    def issue_repository_credential(
        self, installation_id: int, repository_id: int, repository_full_name: str
    ) -> GitHubRepositoryCredential:
        ...


class GitHubAppClient:
    """Accesses repositories through short-lived installation tokens."""

    def __init__(self, app_id: str, private_key: str, api_url: str = "https://api.github.com") -> None:
        self.app_id = str(app_id).strip()
        self.private_key = self._normalize_private_key(private_key)
        self.api_url = api_url.rstrip("/")
        self._credential_cache: dict[
            tuple[int, int, str], GitHubRepositoryCredential
        ] = {}
        self._credential_cache_lock = threading.Lock()

    def issue_repository_credential(
        self, installation_id: int, repository_id: int, repository_full_name: str
    ) -> GitHubRepositoryCredential:
        if not self.app_id or not self.private_key:
            raise RuntimeError("GitHub App credentials are not configured")
        repository_full_name = self._normalize_repository_full_name(
            repository_full_name
        )
        if installation_id <= 0 or repository_id <= 0:
            raise ValueError("GitHub App repository binding is incomplete")
        cache_key = (installation_id, repository_id, repository_full_name)
        with self._credential_cache_lock:
            cached = self._credential_cache.get(cache_key)
        if cached is not None and self._credential_is_valid(cached):
            return cached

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
                payload = self._read_json_response(response)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")
            raise RuntimeError(f"GitHub App token request failed ({exc.code}): {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"GitHub App token request failed: {exc.reason}") from exc
        token = str(payload.get("token") or "")
        if not token:
            raise RuntimeError("GitHub App token response did not contain a token")
        credential = GitHubRepositoryCredential(
            clone_url=f"https://github.com/{repository_full_name}.git",
            token=token,
            expires_at=str(payload.get("expires_at") or ""),
        )
        with self._credential_cache_lock:
            self._credential_cache[cache_key] = credential
        return credential

    def list_installations(self) -> list[dict]:
        installations: list[dict] = []
        page = 1
        while True:
            payload = self._app_request(
                "GET",
                f"/app/installations?per_page=100&page={page}",
            )
            if not isinstance(payload, list):
                raise RuntimeError("GitHub installations response is invalid")
            installations.extend(
                {
                    "id": int(item.get("id") or 0),
                    "account_login": str((item.get("account") or {}).get("login") or ""),
                    "account_type": str((item.get("account") or {}).get("type") or ""),
                    "repository_selection": str(item.get("repository_selection") or ""),
                }
                for item in payload
                if isinstance(item, dict) and item.get("id")
            )
            if len(payload) < 100:
                return installations
            page += 1

    def list_installation_repositories(self, installation_id: int) -> list[dict]:
        token_payload = self._app_request(
            "POST",
            f"/app/installations/{installation_id}/access_tokens",
            {"permissions": {"contents": "read", "metadata": "read"}},
        )
        token = str(token_payload.get("token") or "")
        if not token:
            raise RuntimeError("GitHub App token response did not contain a token")
        repositories: list[dict] = []
        page = 1
        while True:
            payload = self._request(
                "GET",
                f"/installation/repositories?per_page=100&page={page}",
                authorization=f"Bearer {token}",
            )
            if not isinstance(payload, dict):
                raise RuntimeError("GitHub repositories response is invalid")
            items = payload.get("repositories")
            if not isinstance(items, list):
                raise RuntimeError("GitHub repositories response is invalid")
            repositories.extend(
                {
                    "id": int(repo.get("id") or 0),
                    "full_name": str(repo.get("full_name") or ""),
                    "private": bool(repo.get("private")),
                    "default_branch": str(repo.get("default_branch") or "main"),
                }
                for repo in items
                if (
                    isinstance(repo, dict)
                    and repo.get("id")
                    and repo.get("full_name")
                )
            )
            if len(items) < 100:
                return repositories
            page += 1

    def list_repository_branches(
        self,
        installation_id: int,
        repository_id: int,
        repository_full_name: str,
    ) -> list[GitHubRepositoryBranch]:
        repository_full_name = self._normalize_repository_full_name(
            repository_full_name
        )
        credential = self.issue_repository_credential(
            installation_id,
            repository_id,
            repository_full_name,
        )
        owner, repository = repository_full_name.split("/", 1)
        encoded_repository = f"{quote(owner, safe='')}/{quote(repository, safe='')}"
        branches: list[GitHubRepositoryBranch] = []
        page = 1
        while True:
            payload = self._request(
                "GET",
                f"/repos/{encoded_repository}/branches?per_page=100&page={page}",
                authorization=f"Bearer {credential.token}",
            )
            if not isinstance(payload, list):
                raise RuntimeError("GitHub branch response is invalid")
            for item in payload:
                if not isinstance(item, dict):
                    continue
                commit = item.get("commit")
                if not isinstance(commit, dict):
                    continue
                commit_sha = str(commit.get("sha") or "")
                name = str(item.get("name") or "")
                if name and commit_sha:
                    branches.append(
                        GitHubRepositoryBranch(name=name, commit_sha=commit_sha)
                    )
            if len(payload) < 100:
                break
            page += 1
        return branches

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

    @staticmethod
    def _normalize_repository_full_name(value: str) -> str:
        full_name = str(value or "").strip().strip("/")
        parts = full_name.split("/")
        if len(parts) != 2 or not all(parts):
            raise ValueError("GitHub repository binding is invalid")
        return full_name

    @staticmethod
    def _credential_is_valid(credential: GitHubRepositoryCredential) -> bool:
        try:
            expires_at = datetime.fromisoformat(
                credential.expires_at.replace("Z", "+00:00")
            )
        except ValueError:
            return False
        return expires_at > datetime.now(timezone.utc) + timedelta(minutes=1)

    @staticmethod
    def _read_json_response(response):
        try:
            return json.loads(response.read().decode())
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RuntimeError("GitHub API returned an invalid response") from exc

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
                return self._read_json_response(response)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")
            raise RuntimeError(f"GitHub API request failed ({exc.code}): {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"GitHub API request failed: {exc.reason}") from exc
