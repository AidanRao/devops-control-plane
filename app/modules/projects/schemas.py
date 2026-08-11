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
    current_user_role: Literal["OWNER", "DEVELOPER", "REPORTER"]
    permissions: List[str] = Field(default_factory=list)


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


class UserSummaryView(BaseModel):
    id: str
    sso_user_id: str
    email: Optional[str] = None
    username: Optional[str] = None
    avatar_url: Optional[str] = None


class UserSummariesResponse(BaseModel):
    items: List[UserSummaryView] = Field(default_factory=list)


class ProjectMemberView(BaseModel):
    user: UserSummaryView
    role: Literal["OWNER", "DEVELOPER", "REPORTER"]
    created_at: datetime
    updated_at: datetime


class ProjectMembersResponse(BaseModel):
    items: List[ProjectMemberView] = Field(default_factory=list)


class ProjectMemberPayload(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=64)
    role: Literal["DEVELOPER", "REPORTER"]


class ProjectMemberRolePayload(BaseModel):
    role: Literal["DEVELOPER", "REPORTER"]


class OwnershipTransferPayload(BaseModel):
    new_owner_user_id: str = Field(..., min_length=1, max_length=64)
