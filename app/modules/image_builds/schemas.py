from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CreateImageBuildRequest(BaseModel):
    git_branch: str = Field(..., max_length=300)
    image_tag: str = Field(default="", max_length=200)
    tag_mode: Literal["Auto", "Manual"] = "Auto"
    commit_sha: str = Field(default="", max_length=80)

class ImageBuildStepView(BaseModel):
    id: str
    build_id: str
    name: str
    status: str
    command: str = ""
    stdout: str = ""
    stderr: str = ""
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    exit_code: Optional[int] = None


class ImageBuildView(BaseModel):
    id: str
    project_id: str
    service_id: str
    agent_id: str
    git_repository: str
    git_branch: str
    dockerfile_path: str = "Dockerfile"
    build_context_dir: str
    image_tag: str
    resolved_image: str
    image_digest: str = ""
    multi_platform_build_enabled: bool = False
    build_platforms: List[str] = Field(default_factory=list)
    build_timeout_minutes: int = 10
    build_number: int = 0
    commit_sha: str = ""
    trigger_type: str = "Manual"
    trigger_ref: str = ""
    trigger_payload: dict = Field(default_factory=dict)
    delivery_run_id: Optional[str] = None
    status: str
    steps: List[ImageBuildStepView] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None


class ImageBuildsResponse(BaseModel):
    items: List[ImageBuildView] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 10


class ImageBuildBranchView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    commit_sha: str
    short_commit: str


class ImageBuildBranchesResponse(BaseModel):
    items: List[ImageBuildBranchView] = Field(default_factory=list)


class BuildPrecheckRequest(BaseModel):
    agent_id: str = Field(..., min_length=1, max_length=200)
    github_installation_id: int = Field(..., gt=0)
    github_repository_id: int = Field(..., gt=0)
    github_repository_full_name: str = Field(..., min_length=3, max_length=300)
    git_ref: str = Field(..., min_length=1, max_length=300)
    dockerfile_path: str = Field(..., min_length=1, max_length=1000)
    build_context_dir: str = Field(..., min_length=1, max_length=1000)
    multi_platform_enabled: bool = False
    platforms: List[Literal["linux/amd64", "linux/arm64"]] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_platforms(self):
        if self.multi_platform_enabled and not self.platforms:
            raise ValueError("at least one build platform is required")
        if not self.multi_platform_enabled:
            self.platforms = []
        self.platforms = list(dict.fromkeys(self.platforms))
        return self


class BuildPrecheckItemView(BaseModel):
    key: str
    status: str
    message: str = ""


class BuildPrecheckGroupView(BaseModel):
    key: str
    status: str
    items: List[BuildPrecheckItemView]


class BuildPrecheckInputView(BaseModel):
    agent_id: str
    github_installation_id: int
    github_repository_id: int
    github_repository_full_name: str
    git_ref: str
    dockerfile_path: str
    build_context_dir: str
    multi_platform_enabled: bool
    platforms: List[str]


class BuildPrecheckView(BaseModel):
    id: str
    status: str
    input: BuildPrecheckInputView
    groups: List[BuildPrecheckGroupView]
