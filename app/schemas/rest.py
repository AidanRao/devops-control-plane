from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CreateCommandRequest(BaseModel):
    targets: List[str] = Field(
        default_factory=list,
        description="目标 Agent ID 列表；为空时表示广播到所有在线 Agent。",
    )
    command: str = Field(..., description="要执行的命令文本，例如 'uname -a'。")
    workDir: Optional[str] = Field(
        default=None,
        description="本次命令执行的工作目录；为空时使用 Agent 侧默认（shell.workDir 或进程当前目录）。",
        max_length=1024,
    )
    timeoutSeconds: int = Field(30, description="命令最大执行时间（秒）。")
    idempotencyKey: Optional[str] = Field(
        default=None,
        description="幂等键，MVP 仅存储，不做完整幂等实现。",
    )


class CreateCommandResponse(BaseModel):
    task_uuid: str


class CommandResultSummary(BaseModel):
    agent_id: str
    status: str
    exitCode: Optional[int] = None
    stdout: Optional[str] = None
    stderr: Optional[str] = None


class CommandStatusResponse(BaseModel):
    task_uuid: str
    status: str
    results: List[CommandResultSummary] = Field(
        default_factory=list,
        description="按 agent 聚合的执行结果列表。",
    )


class AgentCommandHistoryItem(BaseModel):
    """单个 Agent 的历史命令条目（按 Agent 聚合视角）。"""

    task_uuid: str
    command: str
    status: str = Field(
        ..., description="该 Agent 上的执行状态：Dispatching / Running / Finished 等。"
    )
    exitCode: Optional[int] = None
    createdAt: datetime = Field(..., description="命令创建时间（UTC）。")
    stdout: Optional[str] = None
    stderr: Optional[str] = None


class AgentCommandHistoryResponse(BaseModel):
    device_id: str
    items: List[AgentCommandHistoryItem] = Field(default_factory=list)


class AgentInfo(BaseModel):
    """Agent 的最小视图（在线 + 已持久化离线）。"""

    device_id: str = Field(..., description="设备 ID（device_id）。")
    online: bool = Field(..., description="当前是否在线。")
    hasDeviceToken: bool = Field(
        ..., description="当前是否存在有效的 deviceToken（可来自持久化恢复）。"
    )
    lastHeartbeat: Optional[datetime] = Field(
        default=None,
        description="最近一次接收到的心跳时间（UTC）。",
    )
    cpuPercent: Optional[float] = Field(default=None, description="CPU 使用率百分比。")
    memPercent: Optional[float] = Field(default=None, description="内存使用率百分比。")
    memUsed: Optional[int] = Field(default=None, description="已用内存（bytes）。")
    memTotal: Optional[int] = Field(default=None, description="总内存（bytes）。")
    remark: Optional[str] = Field(default=None, description="Agent 备注。")


class AgentsResponse(BaseModel):
    agents: List[AgentInfo] = Field(
        default_factory=list,
        description="当前 Agent 列表（包含在线与已持久化离线设备）。",
    )


class UpdateAgentRemarkRequest(BaseModel):
    remark: str = Field(
        default="",
        max_length=100,
        description="Agent 备注（<=100 字）。空字符串表示清空。",
    )


class UpdateAgentRemarkResponse(BaseModel):
    device_id: str
    remark: Optional[str] = None


class CreateTerminalSessionRequest(BaseModel):
    shell: str = Field(default="/bin/zsh", description="要启动的 shell 路径。")
    cwd: str = Field(default="", description="session 初始工作目录。")
    env: Optional[dict[str, str]] = Field(
        default=None,
        description="会话初始环境变量补丁。",
    )
    cols: int = Field(default=120, description="终端列数。")
    rows: int = Field(default=32, description="终端行数。")
    title: str = Field(default="", description="session 展示标题。")


class TerminalSession(BaseModel):
    sessionId: str
    deviceId: str
    status: str
    title: str
    shell: str
    cwd: Optional[str] = None
    envSummary: Optional[dict[str, str]] = None
    cols: int
    rows: int
    createdAt: str
    updatedAt: str
    lastActiveAt: str
    exitCode: Optional[int] = None
    closeReason: Optional[str] = None


class CreateTerminalSessionResponse(BaseModel):
    session: TerminalSession


class ListTerminalSessionsResponse(BaseModel):
    items: List[TerminalSession] = Field(default_factory=list)


class TerminalSessionSnapshot(BaseModel):
    session: TerminalSession
    capabilities: dict[str, bool]
    seq: int
    connectedClients: int = 0


class UpdateTerminalSessionRequest(BaseModel):
    title: str = Field(default="", description="更新后的会话标题。")


class DeleteTerminalSessionResponse(BaseModel):
    ok: bool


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
    environment_name: str = "dev"
    docker_name: str = ""
    driver: str = "bridge"
    created_at: datetime
    updated_at: datetime


class ProjectNetworksResponse(BaseModel):
    items: List[ProjectNetworkView] = Field(default_factory=list)


class ImageRegistryPayload(BaseModel):
    name: str = Field(..., max_length=120)
    registry_type: str = Field(default="aliyun_acr", max_length=60)
    registry_url: str = Field(..., max_length=500)
    auth_config: dict[str, str] = Field(default_factory=dict)


class ImageRegistryView(BaseModel):
    id: str
    name: str
    registry_type: str
    registry_url: str
    auth_config: dict[str, str] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class ImageRegistriesResponse(BaseModel):
    items: List[ImageRegistryView] = Field(default_factory=list)


class ImageNamespacePayload(BaseModel):
    registry_id: str = Field(..., max_length=64)
    name: str = Field(..., max_length=300)
    username: str = Field(default="", max_length=300)
    password: str = Field(default="", max_length=1000)
    api_client_id: str = Field(default="", max_length=300)
    api_client_secret: str = Field(default="", max_length=1000)


class ImageNamespaceView(BaseModel):
    id: str
    registry_id: str
    name: str
    username: str = ""
    has_password: bool = False
    api_client_id: str = ""
    has_api_client_secret: bool = False
    is_healthy: bool
    health_status: str = "unknown"
    last_checked_at: datetime
    repository_count: int = 0
    created_at: datetime
    updated_at: datetime


class ImageRepositoryPayload(BaseModel):
    namespace_id: str = Field(..., max_length=64)
    name: str = Field(..., max_length=300)


class ImageRepositoryView(BaseModel):
    id: str
    registry_id: str
    namespace_id: str
    namespace: str
    name: str
    registry_url: str
    full_name: str
    is_healthy: bool
    health_status: str = "unknown"
    last_checked_at: datetime
    last_synced_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class ImageRepositoriesResponse(BaseModel):
    items: List[ImageRepositoryView] = Field(default_factory=list)


class RemoteRepositoryCheckResponse(BaseModel):
    exists: bool


class NamespaceRepositorySyncResponse(BaseModel):
    items: List[ImageRepositoryView] = Field(default_factory=list)
    created_count: int = 0
    existing_count: int = 0


class ImageCatalogNamespaceView(ImageNamespaceView):
    repositories: List[ImageRepositoryView] = Field(default_factory=list)


class ImageCatalogRegistryView(ImageRegistryView):
    namespaces: List[ImageCatalogNamespaceView] = Field(default_factory=list)


class ImageRegistryCatalogResponse(BaseModel):
    items: List[ImageCatalogRegistryView] = Field(default_factory=list)


class AssociatedServiceView(BaseModel):
    id: str
    project_id: str
    project_name: str
    name: str


class ImageRepositoryDetailView(BaseModel):
    repository: ImageRepositoryView
    namespace: ImageNamespaceView
    registry: ImageRegistryView
    services: List[AssociatedServiceView] = Field(default_factory=list)


class ImagePlatformView(BaseModel):
    digest: str = ""
    platform: str = "-"
    size_bytes: int = 0
    created_at: Optional[datetime] = None


class ImageTagView(BaseModel):
    id: str
    repository_id: str
    tag: str
    platforms: List[ImagePlatformView] = Field(default_factory=list)
    synced_at: datetime


class ImageTagsResponse(BaseModel):
    items: List[ImageTagView] = Field(default_factory=list)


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
    ports: List[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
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


class ServiceEnvironmentPayload(BaseModel):
    agent_id: str = Field(..., max_length=200)
    container_base_name: str = Field(..., max_length=200)
    remark: Optional[str] = Field(default=None, max_length=100)
    ports: List[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    volumes: List[str] = Field(default_factory=list)
    network_ids: List[str] = Field(default_factory=list)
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
    default_environment_name: str = "dev"
    project_environments: List[ProjectEnvironmentView] = Field(default_factory=list)
    environments: List[ServiceEnvironmentView] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ServicesResponse(BaseModel):
    items: List[ServiceView] = Field(default_factory=list)


class ContainerPortView(BaseModel):
    private_port: str
    type: str
    public_address: str = ""
    public_port: str = ""


class ContainerResourceUsageView(BaseModel):
    cpu_percent: Optional[float] = None
    cpu_limit: Optional[float] = None
    memory_usage: str = ""
    memory_limit: str = ""
    memory_percent: Optional[float] = None
    disk_read_bytes: Optional[int] = None
    disk_write_bytes: Optional[int] = None
    network_rx_bytes: Optional[int] = None
    network_tx_bytes: Optional[int] = None


class ContainerResourceHistoryPointView(BaseModel):
    sampled_at: datetime
    cpu_percent: Optional[float] = None
    memory_usage: str = ""
    memory_limit: str = ""
    memory_percent: Optional[float] = None
    disk_read_bytes: Optional[int] = None
    disk_write_bytes: Optional[int] = None
    network_rx_bytes: Optional[int] = None
    network_tx_bytes: Optional[int] = None


class ContainerResourceHistoryView(BaseModel):
    agent_id: str
    container_name: str
    items: List[ContainerResourceHistoryPointView] = Field(default_factory=list)


class ContainerImageBuildMetadataView(BaseModel):
    git_branch: str = ""
    commit_sha: str = ""
    commit_info: str = ""


class ContainerStatusView(BaseModel):
    agent_id: str
    container_name: str
    exists: bool
    running: bool
    status: str
    image: str = ""
    command: str = ""
    started_at: str = ""
    finished_at: str = ""
    restart_count: int = 0
    env: dict[str, str] = Field(default_factory=dict)
    ports: List[ContainerPortView] = Field(default_factory=list)
    resources: Optional[ContainerResourceUsageView] = None
    image_build: Optional[ContainerImageBuildMetadataView] = None


class ContainerLogsView(BaseModel):
    agent_id: str
    container_name: str
    logs: str = ""


class ContainerActionResponse(BaseModel):
    action: str
    agent_id: str
    container_name: str
    ok: bool
    message: str = ""


class CreateDeploymentRequest(BaseModel):
    environment_name: str = Field(..., max_length=80)
    image_tag: str = Field(..., max_length=200)


class CreateImageBuildRequest(BaseModel):
    git_branch: str = Field(..., max_length=300)
    image_tag: str = Field(default="", max_length=200)
    tag_mode: Literal["Auto", "Manual"] = "Auto"
    commit_sha: str = Field(default="", max_length=80)


class CreateTaskResponse(BaseModel):
    id: str
    taskId: Optional[str] = None


class UnifiedTaskView(BaseModel):
    id: str
    type: str
    status: str
    celeryTaskId: str
    resourceType: str
    resourceId: str
    attempt: int
    errorCode: Optional[str] = None
    errorMessage: Optional[str] = None
    input: Dict[str, Any] = Field(default_factory=dict)
    result: Dict[str, Any] = Field(default_factory=dict)
    createdAt: datetime
    updatedAt: datetime
    startedAt: Optional[datetime] = None
    finishedAt: Optional[datetime] = None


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
    status: str
    steps: List[DeploymentStepView] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None


class DeploymentsResponse(BaseModel):
    items: List[DeploymentView] = Field(default_factory=list)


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
    build_context_dir: str
    image_tag: str
    resolved_image: str
    multi_platform_build_enabled: bool = False
    build_platforms: List[str] = Field(default_factory=list)
    build_timeout_minutes: int = 10
    build_number: int = 0
    commit_sha: str = ""
    trigger_type: str = "Manual"
    trigger_ref: str = ""
    trigger_payload: dict = Field(default_factory=dict)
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
