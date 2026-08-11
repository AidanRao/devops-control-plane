from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from ...shared.transaction_context import read_session_scope, transaction_scope
from ...shared.utils import utcnow
from ..auth.service import require_current_user
from ..deliveries.models import delivery_runs, delivery_targets
from ..deployments.models import deployments
from ..image_builds.models import image_builds
from ..services.models import services
from ..users.domain import User
from ..users.models import users
from ..workflows.models import workflow_node_attempts, workflow_node_runs, workflow_runs
from .domain import (
    ROLE_PERMISSIONS,
    ProjectMember,
    ProjectPermission,
    ProjectRole,
)
from .models import project_members, project_networks, projects


@dataclass(frozen=True)
class ProjectAccess:
    project_id: str
    user_id: str
    role: ProjectRole
    permissions: frozenset[ProjectPermission]


class ProjectMembershipConflict(RuntimeError):
    pass


class ProjectAccessService:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def access_for(self, project_id: str, user_id: str) -> ProjectAccess | None:
        with read_session_scope(self.session_factory) as session:
            row = session.execute(
                select(project_members.c.role)
                .where(project_members.c.project_id == project_id)
                .where(project_members.c.user_id == user_id)
            ).one_or_none()
        if row is None:
            return None
        role = ProjectRole(row[0])
        return ProjectAccess(project_id, user_id, role, ROLE_PERMISSIONS[role])

    def require(
        self,
        project_id: str,
        user_id: str,
        permission: ProjectPermission,
    ) -> ProjectAccess:
        access = self.access_for(project_id, user_id)
        if access is None:
            raise HTTPException(status_code=404, detail="project not found")
        if permission not in access.permissions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="project permission denied",
            )
        return access

    def list_project_ids(self, user_id: str) -> list[str]:
        with read_session_scope(self.session_factory) as session:
            return list(
                session.scalars(
                    select(project_members.c.project_id)
                    .where(project_members.c.user_id == user_id)
                    .order_by(project_members.c.created_at)
                )
            )

    def list_members(self, project_id: str) -> list[ProjectMember]:
        stmt = (
            select(
                project_members,
                users.c.sso_user_id,
                users.c.email,
                users.c.username,
                users.c.avatar_url,
            )
            .join(users, users.c.id == project_members.c.user_id)
            .where(project_members.c.project_id == project_id)
            .order_by(
                (project_members.c.role == ProjectRole.OWNER.value).desc(),
                func.lower(func.coalesce(users.c.username, users.c.email, users.c.sso_user_id)),
            )
        )
        with read_session_scope(self.session_factory) as session:
            rows = session.execute(stmt).mappings().all()
        return [self._member(row) for row in rows]

    def candidate_users(
        self, project_id: str, query: str = "", limit: int = 20
    ) -> list[User]:
        member_ids = select(project_members.c.user_id).where(
            project_members.c.project_id == project_id
        )
        stmt = select(users).where(users.c.id.not_in(member_ids))
        clean_query = query.strip()
        if clean_query:
            pattern = f"%{clean_query.lower()}%"
            stmt = stmt.where(
                or_(
                    func.lower(users.c.sso_user_id).like(pattern),
                    func.lower(func.coalesce(users.c.email, "")).like(pattern),
                    func.lower(func.coalesce(users.c.username, "")).like(pattern),
                )
            )
        stmt = stmt.order_by(
            func.lower(func.coalesce(users.c.username, users.c.email, users.c.sso_user_id))
        ).limit(max(1, min(limit, 50)))
        with read_session_scope(self.session_factory) as session:
            rows = session.execute(stmt).mappings().all()
        return [User(**dict(row)) for row in rows]

    def add_member(
        self, project_id: str, user_id: str, role: ProjectRole
    ) -> ProjectMember:
        if role is ProjectRole.OWNER:
            raise ValueError("OWNER can only be assigned by ownership transfer")
        now = utcnow()
        try:
            with transaction_scope(self.session_factory) as session:
                if session.scalar(select(users.c.id).where(users.c.id == user_id)) is None:
                    raise KeyError("user not found")
                session.execute(
                    project_members.insert().values(
                        project_id=project_id,
                        user_id=user_id,
                        role=role.value,
                        created_at=now,
                        updated_at=now,
                    )
                )
        except IntegrityError as exc:
            raise ProjectMembershipConflict("user is already a project member") from exc
        return self.get_member(project_id, user_id)

    def get_member(self, project_id: str, user_id: str) -> ProjectMember:
        for member in self.list_members(project_id):
            if member.user_id == user_id:
                return member
        raise KeyError("project member not found")

    def update_member(
        self, project_id: str, user_id: str, role: ProjectRole
    ) -> ProjectMember:
        if role is ProjectRole.OWNER:
            raise ValueError("OWNER can only be assigned by ownership transfer")
        with transaction_scope(self.session_factory) as session:
            current_role = session.scalar(
                select(project_members.c.role)
                .where(project_members.c.project_id == project_id)
                .where(project_members.c.user_id == user_id)
            )
            if current_role is None:
                raise KeyError("project member not found")
            if current_role == ProjectRole.OWNER.value:
                raise ValueError("project owner can only be changed by ownership transfer")
            session.execute(
                project_members.update()
                .where(project_members.c.project_id == project_id)
                .where(project_members.c.user_id == user_id)
                .values(role=role.value, updated_at=utcnow())
            )
        return self.get_member(project_id, user_id)

    def remove_member(self, project_id: str, user_id: str) -> None:
        with transaction_scope(self.session_factory) as session:
            role = session.scalar(
                select(project_members.c.role)
                .where(project_members.c.project_id == project_id)
                .where(project_members.c.user_id == user_id)
            )
            if role is None:
                raise KeyError("project member not found")
            if role == ProjectRole.OWNER.value:
                raise ValueError("project owner cannot be removed")
            session.execute(
                project_members.delete()
                .where(project_members.c.project_id == project_id)
                .where(project_members.c.user_id == user_id)
            )

    def transfer_ownership(
        self, project_id: str, owner_user_id: str, new_owner_user_id: str
    ) -> list[ProjectMember]:
        if owner_user_id == new_owner_user_id:
            raise ValueError("new owner must be another project member")
        now = utcnow()
        with transaction_scope(self.session_factory) as session:
            session.execute(
                select(projects.c.id)
                .where(projects.c.id == project_id)
                .with_for_update()
            ).one_or_none()
            rows = session.execute(
                select(project_members.c.user_id, project_members.c.role)
                .where(project_members.c.project_id == project_id)
            ).all()
            roles = {row.user_id: row.role for row in rows}
            if roles.get(owner_user_id) != ProjectRole.OWNER.value:
                raise HTTPException(status_code=403, detail="project permission denied")
            if new_owner_user_id not in roles:
                raise KeyError("new owner must be an existing project member")
            session.execute(
                project_members.update()
                .where(project_members.c.project_id == project_id)
                .where(project_members.c.user_id == owner_user_id)
                .values(role=ProjectRole.DEVELOPER.value, updated_at=now)
            )
            session.execute(
                project_members.update()
                .where(project_members.c.project_id == project_id)
                .where(project_members.c.user_id == new_owner_user_id)
                .values(role=ProjectRole.OWNER.value, updated_at=now)
            )
        return self.list_members(project_id)

    def resolve_project_id(self, path_params: dict[str, str]) -> str | None:
        if project_id := path_params.get("project_id"):
            return project_id
        with read_session_scope(self.session_factory) as session:
            if network_id := path_params.get("network_id"):
                return session.scalar(
                    select(project_networks.c.project_id).where(
                        project_networks.c.id == network_id
                    )
                )
            if service_id := path_params.get("service_id"):
                return session.scalar(
                    select(services.c.project_id).where(services.c.id == service_id)
                )
            if build_id := path_params.get("build_id"):
                return session.scalar(
                    select(services.c.project_id)
                    .join(image_builds, image_builds.c.service_id == services.c.id)
                    .where(image_builds.c.id == build_id)
                )
            if deployment_id := path_params.get("deployment_id"):
                return session.scalar(
                    select(services.c.project_id)
                    .join(deployments, deployments.c.service_id == services.c.id)
                    .where(deployments.c.id == deployment_id)
                )
            if delivery_run_id := path_params.get("delivery_run_id"):
                return session.scalar(
                    select(services.c.project_id)
                    .join(delivery_runs, delivery_runs.c.service_id == services.c.id)
                    .where(delivery_runs.c.id == delivery_run_id)
                )
            if delivery_target_id := path_params.get("delivery_target_id"):
                return session.scalar(
                    select(services.c.project_id)
                    .join(delivery_runs, delivery_runs.c.service_id == services.c.id)
                    .join(
                        delivery_targets,
                        delivery_targets.c.delivery_run_id == delivery_runs.c.id,
                    )
                    .where(delivery_targets.c.id == delivery_target_id)
                )
            run_id = path_params.get("run_id") or path_params.get("workflow_run_id")
            if run_id:
                return session.scalar(
                    select(workflow_runs.c.project_id).where(workflow_runs.c.id == run_id)
                )
            if attempt_id := path_params.get("attempt_id"):
                return session.scalar(
                    select(workflow_runs.c.project_id)
                    .join(
                        workflow_node_runs,
                        workflow_node_runs.c.workflow_run_id == workflow_runs.c.id,
                    )
                    .join(
                        workflow_node_attempts,
                        workflow_node_attempts.c.node_run_id == workflow_node_runs.c.id,
                    )
                    .where(workflow_node_attempts.c.id == attempt_id)
                )
        return None

    @staticmethod
    def _member(row) -> ProjectMember:
        return ProjectMember(
            project_id=row["project_id"],
            user_id=row["user_id"],
            role=ProjectRole(row["role"]),
            sso_user_id=row["sso_user_id"],
            email=row["email"],
            username=row["username"],
            avatar_url=row["avatar_url"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )


class RequireProjectPermission:
    def __init__(
        self, permission: ProjectPermission, *, allow_global_workflow: bool = False
    ) -> None:
        self.permission = permission
        self.allow_global_workflow = allow_global_workflow

    async def __call__(
        self,
        request: Request,
        user: User = Depends(require_current_user),
    ) -> ProjectAccess | None:
        service: ProjectAccessService = request.app.state.container.get(
            ProjectAccessService
        )
        path_params = dict(request.path_params)
        project_id = service.resolve_project_id(path_params)
        explicit_project_id = path_params.get("project_id")
        indirect_keys = {
            "network_id",
            "service_id",
            "build_id",
            "deployment_id",
            "delivery_run_id",
            "delivery_target_id",
            "run_id",
            "workflow_run_id",
            "attempt_id",
        }
        if explicit_project_id and indirect_keys.intersection(path_params):
            indirect_params = dict(path_params)
            indirect_params.pop("project_id", None)
            indirect_project_id = service.resolve_project_id(indirect_params)
            if indirect_project_id != explicit_project_id:
                raise HTTPException(status_code=404, detail="project resource not found")
        if project_id is None:
            if self.allow_global_workflow and any(
                key in request.path_params
                for key in ("run_id", "workflow_run_id", "attempt_id")
            ):
                return None
            raise HTTPException(status_code=404, detail="project resource not found")
        return service.require(project_id, user.id, self.permission)


require_project_read = RequireProjectPermission(ProjectPermission.READ)
require_project_write = RequireProjectPermission(ProjectPermission.WRITE)
require_project_delete = RequireProjectPermission(ProjectPermission.DELETE)
require_member_management = RequireProjectPermission(ProjectPermission.MANAGE_MEMBERS)
require_owner_transfer = RequireProjectPermission(ProjectPermission.TRANSFER_OWNERSHIP)
require_workflow_read = RequireProjectPermission(
    ProjectPermission.READ, allow_global_workflow=True
)
require_workflow_write = RequireProjectPermission(
    ProjectPermission.WRITE, allow_global_workflow=True
)
