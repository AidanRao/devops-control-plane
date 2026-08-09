from __future__ import annotations

import uuid
from typing import List, Optional, Protocol

from sqlalchemy import func, select, update

from .domain import ImageBuild
from .models import image_builds
from ..services.models import services
from ..workflows.models import workflow_runs
from ...shared.utils import utcnow
from ...shared.transaction_context import read_session_scope, transaction_scope

class ImageBuildRepository(Protocol):
    def list_builds(
        self,
        project_id: Optional[str] = None,
        service_id: Optional[str] = None,
        offset: int = 0,
        limit: Optional[int] = None,
    ) -> List[ImageBuild]:
        ...

    def count_builds(
        self,
        project_id: Optional[str] = None,
        service_id: Optional[str] = None,
    ) -> int:
        ...

    def get_build(self, build_id: str) -> Optional[ImageBuild]:
        ...

    def save_build(self, build: ImageBuild) -> ImageBuild:
        ...

    def create_build(
        self,
        project_id: str,
        service_id: str,
        agent_id: str,
        git_repository: str,
        git_branch: str,
        dockerfile_path: str,
        build_context_dir: str,
        image_tag: str,
        resolved_image: str,
        image_digest: str = "",
        github_installation_id: int = 0,
        github_repository_id: int = 0,
        github_repository_full_name: str = "",
        image_repository_id: str = "",
        multi_platform_build_enabled: bool = False,
        build_platforms: Optional[List[str]] = None,
        build_timeout_minutes: int = 10,
        build_number: int = 0,
        commit_sha: str = "",
        trigger_type: str = "Manual",
        trigger_ref: str = "",
        trigger_payload: Optional[dict] = None,
        delivery_run_id: Optional[str] = None,
    ) -> ImageBuild:
        ...

    def find_active(self, agent_id: str, service_id: str) -> Optional[ImageBuild]:
        ...

    def max_build_number(self, service_id: str) -> int:
        ...

class PostgresImageBuildRepository:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def list_builds(
        self,
        project_id: Optional[str] = None,
        service_id: Optional[str] = None,
        offset: int = 0,
        limit: Optional[int] = None,
    ) -> List[ImageBuild]:
        stmt = (
            select(image_builds, services.c.project_id.label("project_id"))
            .join(services, image_builds.c.service_id == services.c.id)
            .order_by(image_builds.c.created_at.desc())
        )
        if project_id is not None:
            stmt = stmt.where(services.c.project_id == project_id)
        if service_id is not None:
            stmt = stmt.where(image_builds.c.service_id == service_id)
        if offset:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)
        with read_session_scope(self.session_factory) as session:
            rows = session.execute(stmt).mappings().all()
            return [self._build_with_steps(session, row) for row in rows]

    def count_builds(
        self,
        project_id: Optional[str] = None,
        service_id: Optional[str] = None,
    ) -> int:
        stmt = select(func.count()).select_from(
            image_builds.join(services, image_builds.c.service_id == services.c.id)
        )
        if project_id is not None:
            stmt = stmt.where(services.c.project_id == project_id)
        if service_id is not None:
            stmt = stmt.where(image_builds.c.service_id == service_id)
        with read_session_scope(self.session_factory) as session:
            return int(session.execute(stmt).scalar_one())

    def get_build(self, build_id: str) -> Optional[ImageBuild]:
        with read_session_scope(self.session_factory) as session:
            row = session.execute(
                select(image_builds, services.c.project_id.label("project_id"))
                .join(services, image_builds.c.service_id == services.c.id)
                .where(image_builds.c.id == build_id)
            ).mappings().first()
            return self._build_with_steps(session, row) if row else None

    def save_build(self, build: ImageBuild) -> ImageBuild:
        build.updated_at = utcnow()
        with transaction_scope(self.session_factory) as session:
            values = {
                "service_id": build.service_id,
                "agent_id": build.agent_id,
                "git_repository": build.git_repository,
                "git_branch": build.git_branch,
                "dockerfile_path": build.dockerfile_path,
                "build_context_dir": build.build_context_dir,
                "github_installation_id": build.github_installation_id,
                "github_repository_id": build.github_repository_id,
                "github_repository_full_name": build.github_repository_full_name,
                "image_repository_id": build.image_repository_id,
                "image_tag": build.image_tag,
                "resolved_image": build.resolved_image,
                "image_digest": build.image_digest,
                "multi_platform_build_enabled": build.multi_platform_build_enabled,
                "build_platforms": build.build_platforms,
                "build_timeout_minutes": build.build_timeout_minutes,
                "build_number": int(build.build_number),
                "commit_sha": build.commit_sha,
                "trigger_type": build.trigger_type,
                "trigger_ref": build.trigger_ref,
                "trigger_payload": dict(build.trigger_payload or {}),
                "delivery_run_id": build.delivery_run_id,
                "workflow_run_id": build.workflow_run_id,
                "updated_at": build.updated_at,
            }
            existing = session.execute(
                select(image_builds.c.id).where(image_builds.c.id == build.id)
            ).scalar_one_or_none()
            if existing is None:
                session.execute(image_builds.insert().values(id=build.id, created_at=build.created_at, **values))
            else:
                session.execute(update(image_builds).where(image_builds.c.id == build.id).values(**values))
        return build

    def create_build(
        self,
        project_id: str,
        service_id: str,
        agent_id: str,
        git_repository: str,
        git_branch: str,
        dockerfile_path: str,
        build_context_dir: str,
        image_tag: str,
        resolved_image: str,
        image_digest: str = "",
        github_installation_id: int = 0,
        github_repository_id: int = 0,
        github_repository_full_name: str = "",
        image_repository_id: str = "",
        multi_platform_build_enabled: bool = False,
        build_platforms: Optional[List[str]] = None,
        build_timeout_minutes: int = 10,
        build_number: int = 0,
        commit_sha: str = "",
        trigger_type: str = "Manual",
        trigger_ref: str = "",
        trigger_payload: Optional[dict] = None,
        delivery_run_id: Optional[str] = None,
    ) -> ImageBuild:
        build = ImageBuild(
            id=str(uuid.uuid4()),
            project_id=project_id,
            service_id=service_id,
            agent_id=agent_id,
            git_repository=git_repository,
            git_branch=git_branch,
            dockerfile_path=dockerfile_path,
            build_context_dir=build_context_dir,
            image_tag=image_tag,
            resolved_image=resolved_image,
            image_digest=image_digest,
            github_installation_id=github_installation_id,
            github_repository_id=github_repository_id,
            github_repository_full_name=github_repository_full_name,
            image_repository_id=image_repository_id,
            multi_platform_build_enabled=multi_platform_build_enabled,
            build_platforms=list(build_platforms or []),
            build_timeout_minutes=build_timeout_minutes,
            build_number=build_number,
            commit_sha=commit_sha,
            trigger_type=trigger_type,
            trigger_ref=trigger_ref,
            trigger_payload=dict(trigger_payload or {}),
            delivery_run_id=delivery_run_id,
        )
        return self.save_build(build)

    def find_active(self, agent_id: str, service_id: str) -> Optional[ImageBuild]:
        with read_session_scope(self.session_factory) as session:
            row = session.execute(
                select(image_builds, services.c.project_id.label("project_id"))
                .join(services, image_builds.c.service_id == services.c.id)
                .join(
                    workflow_runs,
                    image_builds.c.workflow_run_id == workflow_runs.c.id,
                )
                .where(image_builds.c.agent_id == agent_id)
                .where(image_builds.c.service_id == service_id)
                .where(
                    workflow_runs.c.status.in_(
                        ["Queued", "Running", "Waiting", "Cancelling"]
                    )
                )
            ).mappings().first()
            return self._build_with_steps(session, row) if row else None

    def max_build_number(self, service_id: str) -> int:
        with read_session_scope(self.session_factory) as session:
            value = session.execute(
                select(func.max(image_builds.c.build_number)).where(
                    image_builds.c.service_id == service_id
                )
            ).scalar_one_or_none()
            return int(value or 0)

    def _build_with_steps(self, session, row) -> ImageBuild:
        execution = self._execution(session, row.get("workflow_run_id"))
        return ImageBuild(
            id=row["id"],
            project_id=row["project_id"],
            service_id=row["service_id"],
            agent_id=row["agent_id"],
            git_repository=row["git_repository"],
            git_branch=row["git_branch"],
            dockerfile_path=row.get("dockerfile_path") or "Dockerfile",
            build_context_dir=row["build_context_dir"],
            image_tag=row["image_tag"],
            resolved_image=row["resolved_image"],
            image_digest=row.get("image_digest") or "",
            github_installation_id=int(row.get("github_installation_id") or 0),
            github_repository_id=int(row.get("github_repository_id") or 0),
            github_repository_full_name=row.get("github_repository_full_name") or "",
            image_repository_id=row.get("image_repository_id") or "",
            multi_platform_build_enabled=bool(row.get("multi_platform_build_enabled") or False),
            build_platforms=list(row.get("build_platforms") or []),
            build_timeout_minutes=int(row.get("build_timeout_minutes") or 10),
            build_number=int(row.get("build_number") or 0),
            commit_sha=row.get("commit_sha") or "",
            trigger_type=row.get("trigger_type") or "Manual",
            trigger_ref=row.get("trigger_ref") or "",
            trigger_payload=dict(row.get("trigger_payload") or {}),
            delivery_run_id=row.get("delivery_run_id"),
            workflow_run_id=row.get("workflow_run_id"),
            status=self._status(execution),
            steps=[],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            started_at=execution.get("started_at") if execution else None,
            finished_at=execution.get("finished_at") if execution else None,
        )

    @staticmethod
    def _execution(session, workflow_run_id: str | None) -> dict:
        if not workflow_run_id:
            return {}
        row = session.execute(
            select(workflow_runs).where(workflow_runs.c.id == workflow_run_id)
        ).mappings().one_or_none()
        return dict(row or {})

    @staticmethod
    def _status(execution: dict) -> str:
        status = str(execution.get("status") or "")
        if status in {"Queued"}:
            return "Pending"
        if status in {"Running", "Waiting", "Cancelling"}:
            return "Running"
        return status or "Pending"
