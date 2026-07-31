from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..projects.schemas import ProjectNetworkView


class StrictPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EnvironmentVariablePayload(StrictPayload):
    id: Optional[str] = Field(default=None, max_length=64)
    key: str = Field(..., min_length=1, max_length=256)
    value: str = ""
    sensitive: bool = False
    note: Optional[str] = Field(default=None, max_length=500)
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class PortMappingPayload(StrictPayload):
    id: Optional[str] = Field(default=None, max_length=64)
    host_port: int = Field(..., ge=1, le=65535)
    container_port: int = Field(..., ge=1, le=65535)
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class BranchTrackingPayload(StrictPayload):
    enabled: bool = False
    operator: Literal["is", "is_not", "in", "not_in"] = "is"
    branches: List[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_rule(self):
        normalized: List[str] = []
        for branch in self.branches:
            value = str(branch or "").strip()
            if not value:
                continue
            if value.startswith("refs/heads/"):
                raise ValueError("branch names must not include refs/heads/")
            if any(char.isspace() for char in value):
                raise ValueError("branch names must not contain whitespace")
            if value not in normalized:
                normalized.append(value)
        self.branches = normalized
        if self.enabled and self.operator in {"is", "is_not"} and len(self.branches) != 1:
            raise ValueError("is and is_not require exactly one branch")
        if self.enabled and self.operator in {"in", "not_in"} and not self.branches:
            raise ValueError("in and not_in require at least one branch")
        return self


class BuildConfigPayload(StrictPayload):
    enabled: bool = False
    agent_id: str = Field(default="", max_length=200)
    github_installation_id: int = Field(default=0, ge=0)
    github_repository_id: int = Field(default=0, ge=0)
    github_repository_full_name: str = Field(default="", max_length=300)
    dockerfile_path: str = Field(default="Dockerfile", max_length=1000)
    context_dir: str = Field(default=".", max_length=1000)
    multi_platform_enabled: bool = False
    platforms: List[Literal["linux/amd64", "linux/arm64"]] = Field(default_factory=list)
    timeout_minutes: int = Field(default=10, ge=1, le=60)

    @model_validator(mode="after")
    def validate_platforms(self):
        self.platforms = list(dict.fromkeys(self.platforms)) if self.multi_platform_enabled else []
        if self.multi_platform_enabled and not self.platforms:
            raise ValueError("at least one build platform is required")
        return self


class BuildConfigView(BuildConfigPayload):
    github_repository_connected_at: Optional[datetime] = None


class HealthCheckPayload(StrictPayload):
    enabled: bool = False
    port: int = Field(default=0, ge=0, le=65535)
    path: str = Field(default="/", max_length=500)
    timeout_seconds: int = Field(default=5, ge=1)
    interval_seconds: int = Field(default=2, ge=0)
    retries: int = Field(default=5, ge=1)

    @model_validator(mode="after")
    def validate_enabled_port(self):
        if self.enabled and self.port < 1:
            raise ValueError("health check port is required when enabled")
        if not self.enabled:
            self.port = 0
        return self


class ServiceDefinitionPayload(StrictPayload):
    name: str = Field(..., min_length=1, max_length=100)
    image_repository_id: str = Field(..., min_length=1, max_length=64)
    network_ids: List[str] = Field(default_factory=list)
    build: BuildConfigPayload = Field(default_factory=BuildConfigPayload)
    health_check: HealthCheckPayload = Field(default_factory=HealthCheckPayload)


class ServiceEnvironmentPayload(StrictPayload):
    agent_id: str = Field(..., min_length=1, max_length=200)
    container_base_name: str = Field(..., min_length=1, max_length=200)
    remark: Optional[str] = Field(default=None, max_length=100)
    ports: List[PortMappingPayload] = Field(default_factory=list)
    env: List[EnvironmentVariablePayload] = Field(default_factory=list)
    volumes: List[str] = Field(default_factory=list)
    memory_limit_mb: int = Field(default=1024, ge=0)
    cpu_limit: float = Field(default=2, ge=0)
    restart_policy: str = Field(default="unless-stopped", max_length=80)
    branch_tracking: BranchTrackingPayload = Field(default_factory=BranchTrackingPayload)


class ServiceCreatePayload(StrictPayload):
    service: ServiceDefinitionPayload
    production: ServiceEnvironmentPayload

    @model_validator(mode="after")
    def validate_production_branch(self):
        if not self.service.build.enabled:
            return self
        tracking = self.production.branch_tracking
        if not tracking.enabled or tracking.operator != "is" or len(tracking.branches) != 1:
            raise ValueError(
                "enabled image builds require exactly one production branch with operator is"
            )
        return self


class CreateServiceEnvironmentPayload(StrictPayload):
    environment_name: str = Field(..., min_length=1, max_length=80)
    agent_id: str = Field(..., min_length=1, max_length=200)
    import_variables_from_environment_name: Optional[str] = Field(default=None, max_length=80)


class ServiceEnvironmentView(ServiceEnvironmentPayload):
    id: str
    project_id: str
    service_id: str
    environment_name: str
    container_name: str
    network_ids: List[str] = Field(default_factory=list)
    networks: List[ProjectNetworkView] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ComposeServiceConfigRequest(StrictPayload):
    content: str = Field(..., min_length=1)


class ComposeServiceIdentityDraft(BaseModel):
    name: str
    image_repository_id: str


class ComposeProductionDraft(BaseModel):
    container_base_name: str
    ports: List[PortMappingPayload] = Field(default_factory=list)
    env: List[EnvironmentVariablePayload] = Field(default_factory=list)
    volumes: List[str] = Field(default_factory=list)
    restart_policy: str = "unless-stopped"


class ComposeServiceDraft(BaseModel):
    service: ComposeServiceIdentityDraft
    production: ComposeProductionDraft


class ServiceView(BaseModel):
    id: str
    project_id: str
    name: str
    image_repository_id: str
    image_repository: str = ""
    network_ids: List[str] = Field(default_factory=list)
    networks: List[ProjectNetworkView] = Field(default_factory=list)
    build: BuildConfigView
    health_check: HealthCheckPayload
    environments: List[ServiceEnvironmentView] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ServicesResponse(BaseModel):
    items: List[ServiceView] = Field(default_factory=list)
