from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from ...shared.utils import utcnow


@dataclass
class DeliveryTarget:
    id: str
    delivery_run_id: str
    environment_name: str
    status: str = "Pending"
    deployment_id: Optional[str] = None
    environment_config_snapshot: dict[str, object] = field(default_factory=dict)
    snapshot_captured_at: Optional[datetime] = None
    error_message: str = ""


@dataclass
class DeliveryRun:
    id: str
    project_id: str
    service_id: str
    github_delivery_id: str
    git_branch: str
    commit_sha: str
    commit_message: str = ""
    github_username: str = ""
    github_avatar_url: str = ""
    github_profile_url: str = ""
    pushed_at: datetime = field(default_factory=utcnow)
    service_config_snapshot: dict[str, object] = field(default_factory=dict)
    trigger_payload: dict[str, object] = field(default_factory=dict)
    status: str = "Queued"
    image_build_id: Optional[str] = None
    error_message: str = ""
    targets: list[DeliveryTarget] = field(default_factory=list)
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None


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
