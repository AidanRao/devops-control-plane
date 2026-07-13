from dataclasses import dataclass, field
from datetime import datetime

from ...shared.utils import utcnow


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
    environment_name: str = "production"
    driver: str = "bridge"
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
