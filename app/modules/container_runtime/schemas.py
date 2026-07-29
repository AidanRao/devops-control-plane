from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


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
    sampled_at: Optional[datetime] = None
    data_source: Literal["snapshot", "live"] = "live"
    is_stale: bool = False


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
