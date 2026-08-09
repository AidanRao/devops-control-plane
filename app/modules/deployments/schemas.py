from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DeploymentView(BaseModel):
    id: str
    project_id: str
    service_id: str
    environment_name: str
    target_agent_id: str
    container_name: str
    image_tag: str
    resolved_image: str
    image_digest: str = ""
    image_repository_id: str = ""
    delivery_run_id: Optional[str] = None
    workflow_run_id: Optional[str] = None
    status: str
    created_at: datetime
    updated_at: datetime
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None


class DeploymentsResponse(BaseModel):
    items: List[DeploymentView] = Field(default_factory=list)
