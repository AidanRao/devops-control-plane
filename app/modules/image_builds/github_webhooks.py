from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac


@dataclass(frozen=True)
class GitHubPushEvent:
    delivery_id: str
    event_name: str
    ref: str
    commit_sha: str
    installation_id: int
    repository_id: int
    commit_message: str
    github_username: str
    github_avatar_url: str
    github_profile_url: str
    audit_payload: dict[str, object]


def verify_github_signature(body: bytes, signature: str, secret: str) -> bool:
    if not secret or not signature.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def parse_github_push(
    payload: dict,
    delivery_id: str,
    event_name: str,
) -> GitHubPushEvent:
    repository = payload.get("repository") or {}
    installation = payload.get("installation") or {}
    sender = payload.get("sender") or {}
    head_commit = payload.get("head_commit") or {}
    full_name = str(repository.get("full_name") or "")
    clone_url = str(repository.get("clone_url") or "")
    ssh_url = str(repository.get("ssh_url") or "")
    ref = str(payload.get("ref") or "")
    after = str(payload.get("after") or "")
    return GitHubPushEvent(
        delivery_id=delivery_id,
        event_name=event_name,
        ref=ref,
        commit_sha=after,
        installation_id=int(installation.get("id") or 0),
        repository_id=int(repository.get("id") or 0),
        commit_message=str(head_commit.get("message") or ""),
        github_username=str(sender.get("login") or ""),
        github_avatar_url=str(sender.get("avatar_url") or ""),
        github_profile_url=str(sender.get("html_url") or ""),
        audit_payload={
            "delivery_id": delivery_id,
            "event": event_name,
            "repository_full_name": full_name,
            "repository_clone_url": clone_url,
            "repository_ssh_url": ssh_url,
            "ref": ref,
            "after": after,
            "sender_login": str(sender.get("login") or ""),
            "sender_avatar_url": str(sender.get("avatar_url") or ""),
            "sender_profile_url": str(sender.get("html_url") or ""),
            "commit_message": str(head_commit.get("message") or ""),
        },
    )
