from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol

import jwt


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
        self.private_key = private_key.replace("\\n", "\n").strip()
        self.api_url = api_url.rstrip("/")

    def issue_repository_credential(
        self, installation_id: int, repository_id: int, repository_full_name: str
    ) -> GitHubRepositoryCredential:
        if not self.app_id or not self.private_key:
            raise RuntimeError("GitHub App credentials are not configured")
        if installation_id <= 0 or repository_id <= 0 or not repository_full_name:
            raise ValueError("GitHub App repository binding is incomplete")
        now = int(time.time())
        app_jwt = jwt.encode(
            {"iat": now - 60, "exp": now + 540, "iss": self.app_id},
            self.private_key,
            algorithm="RS256",
        )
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
