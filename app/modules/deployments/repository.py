from __future__ import annotations

import uuid
from typing import List, Optional, Protocol

from sqlalchemy import delete, func, select

from .domain import Deployment, DeploymentStep
from .models import deployment_steps, deployments
from ...shared.utils import utcnow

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
        status: str = "Pending",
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
        stmt = select(deployments).order_by(deployments.c.created_at.desc())
        if project_id is not None:
            stmt = stmt.where(deployments.c.project_id == project_id)
        if service_id is not None:
            stmt = stmt.where(deployments.c.service_id == service_id)
        if environment_name is not None:
            stmt = stmt.where(deployments.c.environment_name == environment_name)
        with self.session_factory() as session:
            rows = session.execute(stmt).mappings().all()
            return [self._deployment_with_steps(session, row) for row in rows]

    def get_deployment(self, deployment_id: str) -> Optional[Deployment]:
        with self.session_factory() as session:
            row = session.execute(
                select(deployments).where(deployments.c.id == deployment_id)
            ).mappings().first()
            return self._deployment_with_steps(session, row) if row else None

    def save_deployment(self, deployment: Deployment) -> Deployment:
        deployment.updated_at = utcnow()
        with self.session_factory.begin() as session:
            session.execute(delete(deployment_steps).where(deployment_steps.c.deployment_id == deployment.id))
            session.execute(delete(deployments).where(deployments.c.id == deployment.id))
            session.execute(
                deployments.insert().values(
                    id=deployment.id,
                    project_id=deployment.project_id,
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
                    status=deployment.status,
                    created_at=deployment.created_at,
                    updated_at=deployment.updated_at,
                    started_at=deployment.started_at,
                    finished_at=deployment.finished_at,
                )
            )
            for index, step in enumerate(deployment.steps):
                session.execute(
                    deployment_steps.insert().values(
                        id=step.id,
                        deployment_id=deployment.id,
                        name=step.name,
                        status=step.status,
                        command=step.command,
                        stdout=step.stdout,
                        stderr=step.stderr,
                        operation_id=step.operation_id,
                        operation_type=step.operation_type,
                        operation_spec=step.operation_spec,
                        result_code=step.result_code,
                        result_message=step.result_message,
                        result_details=step.result_details,
                        started_at=step.started_at,
                        finished_at=step.finished_at,
                        exit_code=step.exit_code,
                    )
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
        status: str = "Pending",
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
            status=status,
        )
        return self.save_deployment(deployment)

    def find_active(self, target_agent_id: str, container_name: str) -> Optional[Deployment]:
        with self.session_factory() as session:
            row = session.execute(
                select(deployments)
                .where(deployments.c.target_agent_id == target_agent_id)
                .where(deployments.c.container_name == container_name)
                .where(deployments.c.status.in_(["Pending", "Running"]))
            ).mappings().first()
            return self._deployment_with_steps(session, row) if row else None

    def _deployment_with_steps(self, session, row) -> Deployment:
        step_rows = session.execute(
            select(deployment_steps)
            .where(deployment_steps.c.deployment_id == row["id"])
            .order_by(deployment_steps.c.started_at, deployment_steps.c.name)
        ).mappings().all()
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
            status=row["status"],
            steps=[self._step(step_row) for step_row in step_rows],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
        )

    def _step(self, row) -> DeploymentStep:
        return DeploymentStep(
            id=row["id"],
            deployment_id=row["deployment_id"],
            name=row["name"],
            status=row["status"],
            command=row["command"] or "",
            stdout=row["stdout"] or "",
            stderr=row["stderr"] or "",
            operation_id=row.get("operation_id") or "",
            operation_type=row.get("operation_type") or "",
            operation_spec=dict(row.get("operation_spec") or {}),
            result_code=row.get("result_code") or "",
            result_message=row.get("result_message") or "",
            result_details=dict(row.get("result_details") or {}),
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            exit_code=row["exit_code"],
        )
