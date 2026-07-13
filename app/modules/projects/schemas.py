from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ProjectPayload(BaseModel):
    name: str = Field(..., max_length=100)
    description: str = Field(default="", max_length=1000)


class ProjectView(BaseModel):
    id: str
    name: str
    slug: str
    description: str = ""
    created_at: datetime
    updated_at: datetime


class ProjectsResponse(BaseModel):
    items: List[ProjectView] = Field(default_factory=list)


class ProjectEnvironmentPayload(BaseModel):
    name: str = Field(..., max_length=80)


class ProjectEnvironmentView(BaseModel):
    id: str
    project_id: str
    name: str
    is_default: bool = False
    created_at: datetime
    updated_at: datetime


class ProjectEnvironmentsResponse(BaseModel):
    items: List[ProjectEnvironmentView] = Field(default_factory=list)


class ProjectNetworkPayload(BaseModel):
    name: str = Field(..., max_length=100)
    docker_name: str = Field(default="", max_length=200)


class ProjectNetworkView(ProjectNetworkPayload):
    id: str
    project_id: str
    environment_name: str = "production"
    docker_name: str = ""
    driver: str = "bridge"
    created_at: datetime
    updated_at: datetime


class ProjectNetworksResponse(BaseModel):
    items: List[ProjectNetworkView] = Field(default_factory=list)
