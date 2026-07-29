from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

from ..deployments.schemas import DeploymentView
from ..image_builds.schemas import ImageBuildView


class RedeployDeliveryRecordRequest(BaseModel):
    image_strategy: Literal["rebuild", "reuse_existing"] = "rebuild"


class DeliveryTargetView(BaseModel):
    environment_name: str
    status: str
    deployment_id: Optional[str] = None
    error_message: str = ""


class DeliveryRunView(BaseModel):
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
    pushed_at: datetime
    status: str
    image_build_id: Optional[str] = None
    trigger_payload: dict = Field(default_factory=dict)
    error_message: str = ""
    targets: list[DeliveryTargetView] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None


class DeliveryRunsResponse(BaseModel):
    items: list[DeliveryRunView] = Field(default_factory=list)


class DeliveryRecordView(BaseModel):
    id: str
    delivery_run_id: str
    deployment_id: Optional[str] = None
    image_build_id: Optional[str] = None
    project_id: str
    service_id: str
    environment: str
    status: str
    duration_seconds: Optional[int] = None
    git_branch: str
    commit_sha: str
    commit_message: str = ""
    github_username: str = ""
    github_avatar_url: str = ""
    github_profile_url: str = ""
    pushed_at: datetime
    error_message: str = ""


class DeliveryRecordFacets(BaseModel):
    branches: list[str] = Field(default_factory=list)
    environments: list[str] = Field(default_factory=list)
    statuses: list[str] = Field(
        default_factory=lambda: [
            "Ready",
            "Error",
            "Running",
            "Pending",
            "Canceled",
        ]
    )


class DeliveryRecordsResponse(BaseModel):
    items: list[DeliveryRecordView] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 10
    facets: DeliveryRecordFacets = Field(default_factory=DeliveryRecordFacets)


class DeliveryRecordDetailView(DeliveryRecordView):
    github_delivery_id: str
    snapshot: dict = Field(default_factory=dict)
    build: Optional[ImageBuildView] = None
    deployment: Optional[DeploymentView] = None
    build_reused: bool = False
    actions_locked: bool = False
    build_waiting_reason: str = ""
    deployment_waiting_reason: str = ""
