from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import re


@dataclass(frozen=True)
class GitHubPushEvent:
    delivery_id: str
    event_name: str
    ref: str
    commit_sha: str
    repository_identities: list[str]
    installation_id: int
    repository_id: int
    audit_payload: dict[str, object]


def verify_github_signature(body: bytes, signature: str, secret: str) -> bool:
    if not secret or not signature.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def normalize_repository_identity(value: str) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    text = re.sub(r"^git@github\.com:", "", text)
    text = re.sub(r"^https://github\.com/", "", text)
    text = re.sub(r"^http://github\.com/", "", text)
    text = text.removesuffix(".git")
    return text.strip("/")


def repository_matches(service_repository: str, github_identities: list[str]) -> bool:
    service_identity = normalize_repository_identity(service_repository)
    identities = {normalize_repository_identity(item) for item in github_identities}
    return bool(service_identity and service_identity in identities)


def parse_github_push(
    payload: dict,
    delivery_id: str,
    event_name: str,
) -> GitHubPushEvent:
    repository = payload.get("repository") or {}
    installation = payload.get("installation") or {}
    sender = payload.get("sender") or {}
    full_name = str(repository.get("full_name") or "")
    clone_url = str(repository.get("clone_url") or "")
    ssh_url = str(repository.get("ssh_url") or "")
    html_url = str(repository.get("html_url") or "")
    identities = [full_name, clone_url, ssh_url, html_url]
    ref = str(payload.get("ref") or "")
    after = str(payload.get("after") or "")
    return GitHubPushEvent(
        delivery_id=delivery_id,
        event_name=event_name,
        ref=ref,
        commit_sha=after,
        repository_identities=[
            item
            for item in {normalize_repository_identity(value) for value in identities}
            if item
        ],
        installation_id=int(installation.get("id") or 0),
        repository_id=int(repository.get("id") or 0),
        audit_payload={
            "delivery_id": delivery_id,
            "event": event_name,
            "repository_full_name": full_name,
            "repository_clone_url": clone_url,
            "repository_ssh_url": ssh_url,
            "ref": ref,
            "after": after,
            "sender_login": str(sender.get("login") or ""),
        },
    )

