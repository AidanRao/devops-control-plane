from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List

from ...shared.utils import utcnow
from ..projects.domain import ProjectEnvironment, ProjectNetwork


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
    ports: List[Dict[str, Any]] = field(default_factory=list)
    env: List[Dict[str, Any]] = field(default_factory=list)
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
    ports: List[Dict[str, Any]] = field(default_factory=list)
    env: List[Dict[str, Any]] = field(default_factory=list)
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
    default_environment_name: str = "production"
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
