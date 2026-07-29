from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Literal, Optional


class ContainerStatusCollectionError(ValueError):
    """The configured runtime target exists, but live status could not be collected."""


@dataclass
class ContainerPortMapping:
    private_port: str
    type: str
    public_address: str = ""
    public_port: str = ""


@dataclass
class ContainerResourceUsage:
    cpu_percent: Optional[float] = None
    cpu_limit: Optional[float] = None
    memory_usage: str = ""
    memory_limit: str = ""
    memory_percent: Optional[float] = None
    disk_read_bytes: Optional[int] = None
    disk_write_bytes: Optional[int] = None
    network_rx_bytes: Optional[int] = None
    network_tx_bytes: Optional[int] = None


@dataclass
class ContainerImageBuildMetadata:
    git_branch: str = ""
    commit_sha: str = ""
    commit_info: str = ""


@dataclass(frozen=True)
class ContainerResourceHistorySample:
    sampled_at: datetime
    cpu_percent: Optional[float] = None
    memory_usage: str = ""
    memory_limit: str = ""
    memory_percent: Optional[float] = None
    disk_read_bytes: Optional[int] = None
    disk_write_bytes: Optional[int] = None
    network_rx_bytes: Optional[int] = None
    network_tx_bytes: Optional[int] = None


@dataclass(frozen=True)
class ContainerResourceHistory:
    agent_id: str
    container_name: str
    items: List[ContainerResourceHistorySample] = field(default_factory=list)


@dataclass
class ContainerRuntimeStatus:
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
    env: Dict[str, str] = field(default_factory=dict)
    ports: List[ContainerPortMapping] = field(default_factory=list)
    resources: Optional[ContainerResourceUsage] = None
    image_build: Optional[ContainerImageBuildMetadata] = None
    sampled_at: Optional[datetime] = None
    data_source: Literal["snapshot", "live"] = "live"
    is_stale: bool = False


@dataclass
class ContainerRuntimeLogs:
    agent_id: str
    container_name: str
    logs: str = ""


@dataclass
class ContainerActionResult:
    action: str
    agent_id: str
    container_name: str
    ok: bool
    message: str = ""
