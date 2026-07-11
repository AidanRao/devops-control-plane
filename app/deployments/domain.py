from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


SUPPORTED_BUILD_PLATFORMS = ("linux/amd64", "linux/arm64")


@dataclass
class Project:
    id: str
    name: str
    slug: str = ""
    description: str = ""
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)


@dataclass
class ProjectEnvironment:
    id: str
    project_id: str
    name: str
    is_default: bool = False
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)


@dataclass
class ProjectNetwork:
    id: str
    project_id: str
    name: str
    docker_name: str
    environment_name: str = "dev"
    driver: str = "bridge"
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)


@dataclass
class ServiceEnvironment:
    id: str
    project_id: str
    service_id: str
    environment_name: str
    agent_id: str
    container_base_name: str
    container_name: str
    remark: str = ""
    ports: List[str] = field(default_factory=list)
    env: Dict[str, str] = field(default_factory=dict)
    volumes: List[str] = field(default_factory=list)
    network_ids: List[str] = field(default_factory=list)
    networks: List[ProjectNetwork] = field(default_factory=list)
    memory_limit_mb: int = 1024
    cpu_limit: float = 2
    restart_policy: str = "unless-stopped"
    enabled: bool = True
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)


@dataclass
class DockerService:
    id: str
    project_id: str
    name: str
    default_agent_id: str
    container_name: str
    image_repository_id: str
    image_repository: str = ""
    build_enabled: bool = False
    build_agent_id: str = ""
    github_installation_id: int = 0
    github_repository_id: int = 0
    github_repository_full_name: str = ""
    default_git_branch: str = "main"
    dockerfile_path: str = "Dockerfile"
    build_context_dir: str = "."
    multi_platform_build_enabled: bool = False
    build_platforms: List[str] = field(default_factory=list)
    build_timeout_minutes: int = 10
    ports: List[str] = field(default_factory=list)
    env: Dict[str, str] = field(default_factory=dict)
    volumes: List[str] = field(default_factory=list)
    network_ids: List[str] = field(default_factory=list)
    networks: List[ProjectNetwork] = field(default_factory=list)
    memory_limit_mb: int = 1024
    cpu_limit: float = 2
    restart_policy: str = "unless-stopped"
    health_check_port: int = 0
    health_check_path: str = "/"
    health_check_timeout_seconds: int = 5
    health_check_interval_seconds: int = 2
    health_check_retries: int = 5
    environments: List[ServiceEnvironment] = field(default_factory=list)
    project_environments: List[ProjectEnvironment] = field(default_factory=list)
    default_environment_name: str = "dev"
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)


@dataclass
class DeploymentStep:
    id: str
    deployment_id: str
    name: str
    status: str = "Pending"
    command: str = ""
    stdout: str = ""
    stderr: str = ""
    operation_id: str = ""
    operation_type: str = ""
    operation_spec: Dict[str, object] = field(default_factory=dict)
    result_code: str = ""
    result_message: str = ""
    result_details: Dict[str, object] = field(default_factory=dict)
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    exit_code: Optional[int] = None


@dataclass
class ImageBuildStep:
    id: str
    build_id: str
    name: str
    status: str = "Pending"
    command: str = ""
    stdout: str = ""
    stderr: str = ""
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    exit_code: Optional[int] = None


@dataclass
class ImageBuildBranch:
    name: str
    commit_sha: str
    short_commit: str


@dataclass
class Deployment:
    id: str
    project_id: str
    service_id: str
    target_agent_id: str
    container_name: str
    image_tag: str
    resolved_image: str
    environment_name: str = "dev"
    status: str = "Pending"
    steps: List[DeploymentStep] = field(default_factory=list)
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None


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
    multi_platform_build_enabled: bool = False
    build_platforms: List[str] = field(default_factory=list)
    build_timeout_minutes: int = 10
    build_number: int = 0
    commit_sha: str = ""
    trigger_type: str = "Manual"
    trigger_ref: str = ""
    trigger_payload: Dict[str, object] = field(default_factory=dict)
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


@dataclass
class CommandExecutionResult:
    exit_code: int
    stdout: str = ""
    stderr: str = ""
