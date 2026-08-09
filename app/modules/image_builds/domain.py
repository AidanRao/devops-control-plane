from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

from ...shared.utils import utcnow


SUPPORTED_BUILD_PLATFORMS = ("linux/amd64", "linux/arm64")


@dataclass
class ImageBuildStep:
    id: str
    build_id: str
    name: str
    status: str = "Pending"
    command: str = ""
    command_id: str = ""
    message: str = ""
    output_truncated: bool = False
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    exit_code: Optional[int] = None


@dataclass
class ImageBuildBranch:
    name: str
    commit_sha: str
    short_commit: str


@dataclass
class ImageBuild:
    id: str
    project_id: str
    service_id: str
    agent_id: str
    git_repository: str
    git_branch: str
    build_context_dir: str
    image_tag: str
    resolved_image: str
    image_digest: str = ""
    dockerfile_path: str = "Dockerfile"
    github_installation_id: int = 0
    github_repository_id: int = 0
    github_repository_full_name: str = ""
    image_repository_id: str = ""
    multi_platform_build_enabled: bool = False
    build_platforms: List[str] = field(default_factory=list)
    build_timeout_minutes: int = 10
    build_number: int = 0
    commit_sha: str = ""
    trigger_type: str = "Manual"
    trigger_ref: str = ""
    trigger_payload: Dict[str, object] = field(default_factory=dict)
    delivery_run_id: Optional[str] = None
    workflow_run_id: Optional[str] = None
    status: str = "Pending"
    steps: List[ImageBuildStep] = field(default_factory=list)
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None


@dataclass
class ImageBuildPage:
    items: List[ImageBuild]
    total: int
    page: int
    page_size: int
