from datetime import datetime
from typing import Annotated, Literal, Optional, Union

from pydantic import BaseModel, Field

from ..deployments.schemas import DeploymentView
from ..image_builds.schemas import ImageBuildView


class RedeployDeliveryRecordRequest(BaseModel):
    image_strategy: Literal["rebuild", "reuse_existing"] = "rebuild"

class RollbackDeliveryRecordRequest(BaseModel):
    config_strategy: Literal["latest", "target"] = "latest"


class DeliveryTargetView(BaseModel):
    environment_name: str
    status: str
    deployment_id: Optional[str] = None
    error_message: str = ""


class GitHubUserMetadataView(BaseModel):
    login: str = ""
    avatar_url: str = ""
    profile_url: str = ""


class CommitAuthorMetadataView(BaseModel):
    name: str = ""
    email: str = ""
    username: str = ""


class GitHubMetadataView(BaseModel):
    github_user: GitHubUserMetadataView = Field(
        default_factory=GitHubUserMetadataView,
    )
    commit_author: CommitAuthorMetadataView = Field(
        default_factory=CommitAuthorMetadataView,
    )


class GitDeliverySourceView(BaseModel):
    type: Literal["git"] = "git"
    reference_type: Literal["branch", "commit"] = "branch"
    branch: Optional[str] = None
    commit_sha: str
    message: str = ""
    github_metadata: GitHubMetadataView = Field(default_factory=GitHubMetadataView)


class ImageDeliverySourceView(BaseModel):
    type: Literal["image"] = "image"
    repository_id: str
    repository: str
    short_repository: str
    tag: str
    digest: str


DeliverySourceView = Annotated[
    Union[GitDeliverySourceView, ImageDeliverySourceView],
    Field(discriminator="type"),
]


class RollbackReleaseSummary(BaseModel):
    id: str
    environment: str
    source: DeliverySourceView
    image_repository: str = ""
    image_tag: str = ""
    image_digest: str = ""
    deployed_at: Optional[datetime] = None


class RollbackPreviewResponse(BaseModel):
    allowed: bool
    validation_pending: bool
    disabled_reason: str = ""
    environment: str
    current: Optional[RollbackReleaseSummary] = None
    target: RollbackReleaseSummary


class DeliveryRunView(BaseModel):
    id: str
    project_id: str
    service_id: str
    trigger_id: str
    source: DeliverySourceView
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
    source: DeliverySourceView
    trigger_type: Literal["push", "manual", "redeploy", "rollback"] = "push"
    source_delivery_target_id: Optional[str] = None
    pushed_at: datetime
    image_repository: str = ""
    image_tag: str = ""
    image_digest: str = ""
    deployed_at: Optional[datetime] = None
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
    workflow_run_id: str
    trigger_id: str
    snapshot: dict = Field(default_factory=dict)
    build: Optional[ImageBuildView] = None
    deployment: Optional[DeploymentView] = None
    build_reused: bool = False
    actions_locked: bool = False
    build_waiting_reason: str = ""
    deployment_waiting_reason: str = ""
