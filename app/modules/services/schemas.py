from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..projects.schemas import ProjectEnvironmentView, ProjectNetworkView


class EnvironmentVariablePayload(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64)
    key: str = Field(..., min_length=1, max_length=256)
    value: str = ""
    sensitive: bool = False
    note: Optional[str] = Field(default=None, max_length=500)
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class PortMappingPayload(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64)
    host_port: int = Field(..., ge=1, le=65535)
    container_port: int = Field(..., ge=1, le=65535)
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class ServicePayload(BaseModel):
    name: str = Field(..., max_length=100)
    default_agent_id: str = Field(..., max_length=200)
    container_name: str = Field(..., max_length=200)
    image_repository_id: str = Field(..., max_length=64)
    build_enabled: bool = False
    build_agent_id: str = Field(default="", max_length=200)
    github_installation_id: int = Field(default=0, ge=0)
    github_repository_id: int = Field(default=0, ge=0)
    github_repository_full_name: str = Field(default="", max_length=300)
    default_git_branch: str = Field(default="main", max_length=300)
    dockerfile_path: str = Field(default="Dockerfile", max_length=1000)
    build_context_dir: str = Field(default=".", max_length=1000)
    multi_platform_build_enabled: bool = False
    build_platforms: List[Literal["linux/amd64", "linux/arm64"]] = Field(default_factory=list)
    build_timeout_minutes: int = Field(default=10, ge=1, le=60)
    ports: List[PortMappingPayload] = Field(default_factory=list)
    env: List[EnvironmentVariablePayload] = Field(default_factory=list)
    volumes: List[str] = Field(default_factory=list)
    network_ids: List[str] = Field(default_factory=list)
    memory_limit_mb: int = Field(default=1024, ge=1)
    cpu_limit: float = Field(default=2, ge=0.1)
    restart_policy: str = Field(default="unless-stopped", max_length=80)
    health_check_port: int = Field(default=0, ge=0)
    health_check_path: str = Field(default="/", max_length=500)
    health_check_timeout_seconds: int = Field(default=5, ge=1)
    health_check_interval_seconds: int = Field(default=2, ge=0)
    health_check_retries: int = Field(default=5, ge=1)
    environment_configs: List["ServiceEnvironmentConfigPayload"] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_build_platforms(self):
        if self.multi_platform_build_enabled and not self.build_platforms:
            raise ValueError("at least one build platform is required")
        if not self.multi_platform_build_enabled:
            self.build_platforms = []
        self.build_platforms = list(dict.fromkeys(self.build_platforms))
        return self


class ServiceEnvironmentConfigPayload(BaseModel):
    environment_name: str = Field(..., max_length=80)
    enabled: bool = True
    agent_id: str = Field(default="", max_length=200)


class EnableServiceEnvironmentPayload(BaseModel):
    agent_id: str = Field(..., max_length=200)
    import_variables_from_environment_name: Optional[str] = Field(default=None, max_length=80)


class ServiceEnvironmentPayload(BaseModel):
    agent_id: str = Field(..., max_length=200)
    container_base_name: str = Field(..., max_length=200)
    remark: Optional[str] = Field(default=None, max_length=100)
    ports: List[PortMappingPayload] = Field(default_factory=list)
    env: List[EnvironmentVariablePayload] = Field(default_factory=list)
    volumes: List[str] = Field(default_factory=list)
    memory_limit_mb: int = Field(default=1024, ge=1)
    cpu_limit: float = Field(default=2, ge=0.1)
    restart_policy: str = Field(default="unless-stopped", max_length=80)


class ServiceEnvironmentView(ServiceEnvironmentPayload):
    id: str
    project_id: str
    service_id: str
    environment_name: str
    container_name: str
    enabled: bool = True
    network_ids: List[str] = Field(default_factory=list)
    networks: List[ProjectNetworkView] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ComposeServiceConfigRequest(BaseModel):
    content: str = Field(..., min_length=1)


class ServiceView(ServicePayload):
    id: str
    project_id: str
    image_repository: str = ""
    networks: List[ProjectNetworkView] = Field(default_factory=list)
    default_environment_name: str = "production"
    project_environments: List[ProjectEnvironmentView] = Field(default_factory=list)
    environments: List[ServiceEnvironmentView] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ServicesResponse(BaseModel):
    items: List[ServiceView] = Field(default_factory=list)
