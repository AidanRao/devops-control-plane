from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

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


class ProjectRole(StrEnum):
    OWNER = "OWNER"
    DEVELOPER = "DEVELOPER"
    REPORTER = "REPORTER"


class ProjectPermission(StrEnum):
    READ = "project.read"
    WRITE = "project.write"
    DELETE = "project.delete"
    MANAGE_MEMBERS = "project.members.manage"
    TRANSFER_OWNERSHIP = "project.owner.transfer"


ROLE_PERMISSIONS: dict[ProjectRole, frozenset[ProjectPermission]] = {
    ProjectRole.OWNER: frozenset(ProjectPermission),
    ProjectRole.DEVELOPER: frozenset(
        {ProjectPermission.READ, ProjectPermission.WRITE}
    ),
    ProjectRole.REPORTER: frozenset({ProjectPermission.READ}),
}


@dataclass(frozen=True)
class ProjectMember:
    project_id: str
    user_id: str
    role: ProjectRole
    sso_user_id: str
    email: str | None
    username: str | None
    avatar_url: str | None
    created_at: datetime
    updated_at: datetime
