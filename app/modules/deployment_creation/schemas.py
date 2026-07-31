from datetime import datetime
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DeploymentCreationGitOptions(BaseModel):
    enabled: bool
    repository_full_name: str = ""
    repository_url: str = ""
    connected_at: datetime | None = None
    suggested_branches: list[str] = Field(default_factory=list)


class DeploymentCreationImageTag(BaseModel):
    tag: str
    updated_at: datetime | None = None


class DeploymentCreationImageOptions(BaseModel):
    repository_id: str
    repository: str
    tags: list[DeploymentCreationImageTag] = Field(default_factory=list)


class DeploymentCreationOptionsResponse(BaseModel):
    git: DeploymentCreationGitOptions
    image: DeploymentCreationImageOptions
    environments: list[str] = Field(default_factory=list)


class ResolveDeploymentCodeReferenceRequest(StrictRequest):
    reference: str = Field(..., min_length=1, max_length=1000)


class ResolvedDeploymentCodeSource(BaseModel):
    type: Literal["branch", "commit"]
    branch: str | None = None
    commit_sha: str
    short_commit: str
    message: str = ""
    committed_at: datetime | None = None


class DeploymentEnvironmentResolution(BaseModel):
    mode: Literal["resolved", "choose"]
    selected: str | None = None
    candidates: list[str] = Field(default_factory=list)


class ResolveDeploymentCodeReferenceResponse(BaseModel):
    source: ResolvedDeploymentCodeSource
    environment: DeploymentEnvironmentResolution


class GitDeploymentSourceRequest(StrictRequest):
    type: Literal["git"]
    reference_type: Literal["branch", "commit"]
    branch: str | None = Field(default=None, max_length=300)
    commit_sha: str = Field(..., min_length=7, max_length=40)


class ImageDeploymentSourceRequest(StrictRequest):
    type: Literal["image"]
    image_tag: str = Field(..., min_length=1, max_length=200)


DeploymentSourceRequest = Annotated[
    Union[GitDeploymentSourceRequest, ImageDeploymentSourceRequest],
    Field(discriminator="type"),
]


class CreateDeploymentRequest(StrictRequest):
    source: DeploymentSourceRequest
    environment_name: str = Field(..., min_length=1, max_length=80)


class CreateDeploymentResponse(BaseModel):
    id: str
    taskId: str | None = None
    detail_type: Literal["delivery", "deployment"]
