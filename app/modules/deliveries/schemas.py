from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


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
