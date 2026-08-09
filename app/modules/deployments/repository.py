from __future__ import annotations

import uuid
from typing import List, Optional, Protocol

from sqlalchemy import func, select, update

from .domain import Deployment
from .models import deployments
from ..services.models import services
from ..workflows.models import workflow_runs
from ...shared.utils import utcnow
from ...shared.transaction_context import read_session_scope, transaction_scope

class DeploymentRepository(Protocol):
    def list_deployments(
        self,
        project_id: Optional[str] = None,
        service_id: Optional[str] = None,
        environment_name: Optional[str] = None,
    ) -> List[Deployment]:
        ...

    def get_deployment(self, deployment_id: str) -> Optional[Deployment]:
        ...

    def save_deployment(self, deployment: Deployment) -> Deployment:
        ...

    def create_deployment(
        self,
        project_id: str,
        service_id: str,
        environment_name: str,
        target_agent_id: str,
        container_name: str,
        image_tag: str,
        resolved_image: str,
        image_digest: str = "",
        image_repository_id: str = "",
        delivery_run_id: Optional[str] = None,
        service_config_snapshot: Optional[dict] = None,
        environment_config_snapshot: Optional[dict] = None,
    ) -> Deployment:
        ...

    def find_active(self, target_agent_id: str, container_name: str) -> Optional[Deployment]:
        ...

class PostgresDeploymentRepository:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def list_deployments(
        self,
        project_id: Optional[str] = None,
        service_id: Optional[str] = None,
        environment_name: Optional[str] = None,
    ) -> List[Deployment]:
        stmt = (
            select(deployments, services.c.project_id.label("project_id"))
            .join(services, deployments.c.service_id == services.c.id)
            .order_by(deployments.c.created_at.desc())
        )
        if project_id is not None:
            stmt = stmt.where(services.c.project_id == project_id)
        if service_id is not None:
            stmt = stmt.where(deployments.c.service_id == service_id)
        if environment_name is not None:
            stmt = stmt.where(deployments.c.environment_name == environment_name)
        with read_session_scope(self.session_factory) as session:
            rows = session.execute(stmt).mappings().all()
            return [self._deployment_with_steps(session, row) for row in rows]

    def get_deployment(self, deployment_id: str) -> Optional[Deployment]:
        with read_session_scope(self.session_factory) as session:
            row = session.execute(
                select(deployments, services.c.project_id.label("project_id"))
                .join(services, deployments.c.service_id == services.c.id)
                .where(deployments.c.id == deployment_id)
            ).mappings().first()
            return self._deployment_with_steps(session, row) if row else None

    def save_deployment(self, deployment: Deployment) -> Deployment:
        deployment.updated_at = utcnow()
        with transaction_scope(self.session_factory) as session:
            values = dict(
                    service_id=deployment.service_id,
                    environment_name=deployment.environment_name,
                    target_agent_id=deployment.target_agent_id,
                    container_name=deployment.container_name,
                    image_tag=deployment.image_tag,
                    resolved_image=deployment.resolved_image,
                    image_digest=deployment.image_digest,
                    image_repository_id=deployment.image_repository_id,
                    delivery_run_id=deployment.delivery_run_id,
                    service_config_snapshot=dict(deployment.service_config_snapshot),
                    environment_config_snapshot=dict(deployment.environment_config_snapshot),
                    workflow_run_id=deployment.workflow_run_id,
                    created_at=deployment.created_at,
                    updated_at=deployment.updated_at,
            )
            existing = session.scalar(
                select(deployments.c.id).where(deployments.c.id == deployment.id)
            )
            if existing is None:
                session.execute(
                    deployments.insert().values(id=deployment.id, **values)
                )
            else:
                session.execute(
                    update(deployments)
                    .where(deployments.c.id == deployment.id)
                    .values(**values)
                )
        return deployment

    def create_deployment(
        self,
        project_id: str,
        service_id: str,
        environment_name: str,
        target_agent_id: str,
        container_name: str,
        image_tag: str,
        resolved_image: str,
        image_digest: str = "",
        image_repository_id: str = "",
        delivery_run_id: Optional[str] = None,
        service_config_snapshot: Optional[dict] = None,
        environment_config_snapshot: Optional[dict] = None,
    ) -> Deployment:
        deployment = Deployment(
            id=str(uuid.uuid4()),
            project_id=project_id,
            service_id=service_id,
            environment_name=environment_name,
            target_agent_id=target_agent_id,
            container_name=container_name,
            image_tag=image_tag,
            resolved_image=resolved_image,
            image_digest=image_digest,
            image_repository_id=image_repository_id,
            delivery_run_id=delivery_run_id,
            service_config_snapshot=dict(service_config_snapshot or {}),
            environment_config_snapshot=dict(environment_config_snapshot or {}),
        )
        return self.save_deployment(deployment)

    def find_active(self, target_agent_id: str, container_name: str) -> Optional[Deployment]:
        with read_session_scope(self.session_factory) as session:
            row = session.execute(
                select(deployments, services.c.project_id.label("project_id"))
                .join(services, deployments.c.service_id == services.c.id)
                .join(
                    workflow_runs,
                    deployments.c.workflow_run_id == workflow_runs.c.id,
                )
                .where(deployments.c.target_agent_id == target_agent_id)
                .where(deployments.c.container_name == container_name)
                .where(
                    workflow_runs.c.status.in_(
                        ["Queued", "Running", "Waiting", "Cancelling"]
                    )
                )
            ).mappings().first()
            return self._deployment_with_steps(session, row) if row else None

    def _deployment_with_steps(self, session, row) -> Deployment:
        execution = self._execution(session, row.get("workflow_run_id"))
        return Deployment(
            id=row["id"],
            project_id=row["project_id"],
            service_id=row["service_id"],
            environment_name=row.get("environment_name") or "production",
            target_agent_id=row["target_agent_id"],
            container_name=row["container_name"],
            image_tag=row["image_tag"],
            resolved_image=row["resolved_image"],
            image_digest=row.get("image_digest") or "",
            image_repository_id=row.get("image_repository_id") or "",
            delivery_run_id=row.get("delivery_run_id"),
            service_config_snapshot=dict(row.get("service_config_snapshot") or {}),
            environment_config_snapshot=dict(
                row.get("environment_config_snapshot") or {}
            ),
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
        if status == "Queued":
            return "Pending"
        if status in {"Running", "Waiting", "Cancelling"}:
            return "Running"
        return status or "Pending"
