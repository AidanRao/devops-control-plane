from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, TypeAlias

from ...shared.utils import utcnow


def empty_github_metadata() -> dict[str, object]:
    return {
        "github_user": {
            "login": "",
            "avatar_url": "",
            "profile_url": "",
        },
        "commit_author": {
            "name": "",
            "email": "",
            "username": "",
        },
    }


def normalize_github_metadata(value: object) -> dict[str, object]:
    metadata = value if isinstance(value, dict) else {}
    github_user = metadata.get("github_user")
    commit_author = metadata.get("commit_author")
    github_user = github_user if isinstance(github_user, dict) else {}
    commit_author = commit_author if isinstance(commit_author, dict) else {}
    return {
        "github_user": {
            "login": str(github_user.get("login") or ""),
            "avatar_url": str(github_user.get("avatar_url") or ""),
            "profile_url": str(github_user.get("profile_url") or ""),
        },
        "commit_author": {
            "name": str(commit_author.get("name") or ""),
            "email": str(commit_author.get("email") or ""),
            "username": str(commit_author.get("username") or ""),
        },
    }


@dataclass
class DeliveryTarget:
    id: str
    delivery_run_id: str
    environment_name: str
    status: str = "Pending"
    disposition: Optional[str] = None
    deployment_id: Optional[str] = None
    environment_config_snapshot: dict[str, object] = field(default_factory=dict)
    snapshot_captured_at: Optional[datetime] = None
    error_message: str = ""
    disposition_reason: str = ""


@dataclass(frozen=True)
class GitDeliverySource:
    reference_type: str
    commit_sha: str
    branch: Optional[str] = None
    message: str = ""
    github_metadata: dict[str, object] = field(default_factory=empty_github_metadata)


@dataclass(frozen=True)
class ImageDeliverySource:
    repository_id: str
    repository: str
    tag: str
    digest: str

    @property
    def short_repository(self) -> str:
        return self.repository.rstrip("/").rsplit("/", 1)[-1]


DeliverySource: TypeAlias = GitDeliverySource | ImageDeliverySource


@dataclass
class DeliveryRun:
    id: str
    project_id: str
    service_id: str
    trigger_id: str
    source: DeliverySource
    pushed_at: datetime = field(default_factory=utcnow)
    service_config_snapshot: dict[str, object] = field(default_factory=dict)
    trigger_payload: dict[str, object] = field(default_factory=dict)
    status: str = "Queued"
    workflow_run_id: Optional[str] = None
    image_build_id: Optional[str] = None
    error_message: str = ""
    targets: list[DeliveryTarget] = field(default_factory=list)
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None

    @property
    def source_kind(self) -> str:
        return "git" if isinstance(self.source, GitDeliverySource) else "image"

    @property
    def git_branch(self) -> str:
        return (
            self.source.branch or ""
            if isinstance(self.source, GitDeliverySource)
            else ""
        )

    @property
    def commit_sha(self) -> str:
        return self.source.commit_sha if isinstance(self.source, GitDeliverySource) else ""

    @property
    def commit_message(self) -> str:
        return self.source.message if isinstance(self.source, GitDeliverySource) else ""

    @property
    def github_metadata(self) -> dict[str, object]:
        return (
            self.source.github_metadata
            if isinstance(self.source, GitDeliverySource)
            else empty_github_metadata()
        )


@dataclass
class DeliveryRecord:
    run: DeliveryRun
    target: DeliveryTarget
    public_status: str


@dataclass
class DeliveryRecordPage:
    items: list[DeliveryRecord]
    total: int
    page: int
    page_size: int
    branches: list[str] = field(default_factory=list)
    environments: list[str] = field(default_factory=list)
