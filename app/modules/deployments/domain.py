from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

from ...shared.utils import utcnow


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
class Deployment:
    id: str
    project_id: str
    service_id: str
    target_agent_id: str
    container_name: str
    image_tag: str
    resolved_image: str
    image_digest: str = ""
    image_repository_id: str = ""
    environment_name: str = "production"
    delivery_run_id: Optional[str] = None
    service_config_snapshot: Dict[str, object] = field(default_factory=dict)
    environment_config_snapshot: Dict[str, object] = field(default_factory=dict)
    workflow_run_id: Optional[str] = None
    status: str = "Pending"
    steps: List[DeploymentStep] = field(default_factory=list)
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
