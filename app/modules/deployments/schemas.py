from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CreateDeploymentRequest(BaseModel):
    environment_name: str = Field(..., max_length=80)
    image_tag: str = Field(..., max_length=200)

class DeploymentStepView(BaseModel):
    id: str
    deployment_id: str
    name: str
    status: str
    command: str = ""
    stdout: str = ""
    stderr: str = ""
    operation_id: str = ""
    operation_type: str = ""
    operation_spec: dict = Field(default_factory=dict)
    result_code: str = ""
    result_message: str = ""
    result_details: dict = Field(default_factory=dict)
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    exit_code: Optional[int] = None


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
    status: str
    steps: List[DeploymentStepView] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None


class DeploymentsResponse(BaseModel):
    items: List[DeploymentView] = Field(default_factory=list)
