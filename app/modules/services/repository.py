from __future__ import annotations

import uuid
from typing import List, Optional, Protocol

from sqlalchemy import delete, func, select

from .domain import BranchTracking, DockerService, ServiceEnvironment
from .models import service_environments, service_networks, services
from ..projects.domain import ProjectNetwork
from ..projects.models import (
    project_environment_networks,
    project_environments,
    project_networks,
)
from ...shared.utils import utcnow

class ServiceRepository(Protocol):
    def list_services(self, project_id: Optional[str] = None) -> List[DockerService]:
        ...

    def get_service(self, service_id: str) -> Optional[DockerService]:
        ...

    def create_service(self, service: DockerService, production: ServiceEnvironment) -> DockerService:
        ...

    def save_service_with_environments(
        self, service: DockerService, environments: List[ServiceEnvironment]
    ) -> DockerService:
        ...

    def delete_service(self, service_id: str) -> bool:
        ...


class ServiceEnvironmentRepository(Protocol):
    def list_environments(self, service_id: str) -> List[ServiceEnvironment]:
        ...

    def list_all(self) -> List[ServiceEnvironment]:
        ...

    def get_environment(self, service_id: str, environment_name: str) -> Optional[ServiceEnvironment]:
        ...

    def save_environment(self, environment: ServiceEnvironment) -> ServiceEnvironment:
        ...

    def delete_environment(self, service_environment_id: str) -> bool:
        ...

    def count_by_project_environment(self, project_id: str, environment_name: str) -> int:
        ...

class PostgresServiceRepository:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def list_services(self, project_id: Optional[str] = None) -> List[DockerService]:
        stmt = select(services).order_by(services.c.created_at)
        if project_id is not None:
            stmt = stmt.where(services.c.project_id == project_id)
        with self.session_factory() as session:
            rows = session.execute(stmt).mappings().all()
            return [self._service(row, self._service_networks(session, row["id"])) for row in rows]

    def get_service(self, service_id: str) -> Optional[DockerService]:
        with self.session_factory() as session:
            row = session.execute(
                select(services).where(services.c.id == service_id)
            ).mappings().first()
            return self._service(row, self._service_networks(session, service_id)) if row else None

    def create_service(self, service: DockerService, production: ServiceEnvironment) -> DockerService:
        """Persist the service aggregate without exposing a half-created service."""
        service.updated_at = utcnow()
        production.updated_at = service.updated_at
        with self.session_factory.begin() as session:
            self._insert_service(session, service)
            self._replace_service_networks(session, service)
            self._upsert_environment(session, production)
        return service

    def save_service_with_environments(
        self, service: DockerService, environments: List[ServiceEnvironment]
    ) -> DockerService:
        """Atomically update service-level data and every resolved environment network."""
        service.updated_at = utcnow()
        with self.session_factory.begin() as session:
            values = self._service_values(service)
            existing_created_at = session.execute(
                select(services.c.created_at).where(services.c.id == service.id)
            ).scalar_one_or_none()
            if existing_created_at is None:
                raise KeyError("service not found")
            service.created_at = existing_created_at
            session.execute(services.update().where(services.c.id == service.id).values(**values))
            self._replace_service_networks(session, service)
            for environment in environments:
                self._upsert_environment(session, environment)
        return service

    def _service_values(self, service: DockerService) -> dict:
        return {
            "project_id": service.project_id,
            "name": service.name,
            "image_repository_id": service.image_repository_id,
            "build_enabled": service.build_enabled,
            "build_agent_id": service.build_agent_id or None,
            "github_installation_id": service.github_installation_id or None,
            "github_repository_id": service.github_repository_id or None,
            "github_repository_full_name": service.github_repository_full_name or None,
            "github_repository_connected_at": service.github_repository_connected_at,
            "dockerfile_path": service.dockerfile_path,
            "build_context_dir": service.build_context_dir,
            "multi_platform_build_enabled": service.multi_platform_build_enabled,
            "build_platforms": service.build_platforms,
            "build_timeout_minutes": service.build_timeout_minutes,
            "health_check_enabled": service.health_check_port > 0,
            "health_check_port": service.health_check_port or None,
            "health_check_path": service.health_check_path,
            "health_check_timeout_seconds": service.health_check_timeout_seconds,
            "health_check_interval_seconds": service.health_check_interval_seconds,
            "health_check_retries": service.health_check_retries,
            "updated_at": service.updated_at,
        }

    def _insert_service(self, session, service: DockerService) -> None:
        session.execute(
            services.insert().values(
                id=service.id,
                created_at=service.created_at,
                **self._service_values(service),
            )
        )

    def _replace_service_networks(self, session, service: DockerService) -> None:
        session.execute(delete(service_networks).where(service_networks.c.service_id == service.id))
        for position, network_id in enumerate(service.network_ids):
            session.execute(service_networks.insert().values(
                service_id=service.id, network_id=network_id, position=position
            ))

    def _upsert_environment(self, session, environment: ServiceEnvironment) -> None:
        environment.updated_at = utcnow()
        values = {
            "service_id": environment.service_id,
            "project_environment_id": session.scalar(
                select(project_environments.c.id)
                .where(project_environments.c.project_id == environment.project_id)
                .where(project_environments.c.name == environment.environment_name)
            ),
            "agent_id": environment.agent_id,
            "container_base_name": environment.container_base_name,
            "container_name": environment.container_name,
            "remark": environment.remark,
            "ports": environment.ports,
            "env": environment.env,
            "volumes": environment.volumes,
            "memory_limit_mb": int(environment.memory_limit_mb),
            "cpu_limit": float(environment.cpu_limit),
            "restart_policy": environment.restart_policy,
            "branch_tracking_enabled": environment.branch_tracking.enabled,
            "branch_match_operator": environment.branch_tracking.operator,
            "branch_match_values": environment.branch_tracking.branches,
            "updated_at": environment.updated_at,
        }
        if values["project_environment_id"] is None:
            raise KeyError("project environment not found")
        existing = session.execute(
            select(service_environments.c.created_at).where(service_environments.c.id == environment.id)
        ).scalar_one_or_none()
        if existing is None:
            session.execute(service_environments.insert().values(
                id=environment.id, created_at=environment.created_at, **values
            ))
        else:
            environment.created_at = existing
            session.execute(service_environments.update().where(
                service_environments.c.id == environment.id
            ).values(**values))

    def delete_service(self, service_id: str) -> bool:
        with self.session_factory.begin() as session:
            exists = session.execute(
                select(services.c.id).where(services.c.id == service_id)
            ).first()
            if not exists:
                return False
            session.execute(delete(service_networks).where(service_networks.c.service_id == service_id))
            session.execute(delete(services).where(services.c.id == service_id))
            return True

    def _service_networks(self, session, service_id: str) -> List[ProjectNetwork]:
        stmt = (
            select(
                project_networks,
                project_environments.c.name.label("environment_name"),
                project_environment_networks.c.docker_name,
            )
            .select_from(
                service_networks.join(
                    project_networks,
                    service_networks.c.network_id == project_networks.c.id,
                ).join(
                    project_environment_networks,
                    project_networks.c.id
                    == project_environment_networks.c.project_network_id,
                ).join(
                    project_environments,
                    project_environment_networks.c.project_environment_id
                    == project_environments.c.id,
                )
            )
            .where(service_networks.c.service_id == service_id)
            .where(project_environments.c.name == "production")
            .order_by(service_networks.c.position)
        )
        return [self._network(row) for row in session.execute(stmt).mappings().all()]

    def _network(self, row) -> ProjectNetwork:
        return ProjectNetwork(
            id=row["id"],
            project_id=row["project_id"],
            name=row["name"],
            docker_name=row["docker_name"],
            environment_name=row.get("environment_name") or "production",
            driver=row["driver"] or "bridge",
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def _service(self, row, networks: List[ProjectNetwork]) -> DockerService:
        return DockerService(
            id=row["id"],
            project_id=row["project_id"],
            name=row["name"],
            image_repository_id=row["image_repository_id"],
            build_enabled=bool(row["build_enabled"]),
            build_agent_id=row["build_agent_id"] or "",
            github_installation_id=int(row.get("github_installation_id") or 0),
            github_repository_id=int(row.get("github_repository_id") or 0),
            github_repository_full_name=row.get("github_repository_full_name") or "",
            github_repository_connected_at=row.get("github_repository_connected_at"),
            dockerfile_path=row.get("dockerfile_path") or "Dockerfile",
            build_context_dir=row["build_context_dir"] or ".",
            multi_platform_build_enabled=bool(row.get("multi_platform_build_enabled") or False),
            build_platforms=list(row.get("build_platforms") or []),
            build_timeout_minutes=int(row.get("build_timeout_minutes") or 10),
            network_ids=[network.id for network in networks],
            networks=networks,
            health_check_port=row["health_check_port"] or 0,
            health_check_path=row["health_check_path"] or "/",
            health_check_timeout_seconds=row["health_check_timeout_seconds"],
            health_check_interval_seconds=row["health_check_interval_seconds"],
            health_check_retries=row["health_check_retries"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )


class PostgresServiceEnvironmentRepository:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def list_environments(self, service_id: str) -> List[ServiceEnvironment]:
        stmt = (
            self._environment_statement()
            .where(service_environments.c.service_id == service_id)
            .order_by(project_environments.c.name)
        )
        with self.session_factory() as session:
            rows = session.execute(stmt).mappings().all()
            return [self._environment(row, self._environment_networks(session, row["id"])) for row in rows]

    def list_all(self) -> List[ServiceEnvironment]:
        stmt = (
            self._environment_statement()
            .order_by(services.c.project_id, service_environments.c.created_at)
        )
        with self.session_factory() as session:
            rows = session.execute(stmt).mappings().all()
            return [self._environment(row, self._environment_networks(session, row["id"])) for row in rows]

    def get_environment(self, service_id: str, environment_name: str) -> Optional[ServiceEnvironment]:
        with self.session_factory() as session:
            row = session.execute(
                self._environment_statement()
                .where(service_environments.c.service_id == service_id)
                .where(project_environments.c.name == environment_name)
            ).mappings().first()
            return self._environment(row, self._environment_networks(session, row["id"])) if row else None

    def save_environment(self, environment: ServiceEnvironment) -> ServiceEnvironment:
        environment.updated_at = utcnow()
        with self.session_factory.begin() as session:
            existing_created_at = session.execute(
                select(service_environments.c.created_at).where(
                    service_environments.c.id == environment.id
                )
            ).scalar_one_or_none()
            values = {
                "service_id": environment.service_id,
                "project_environment_id": session.scalar(
                    select(project_environments.c.id)
                    .where(project_environments.c.project_id == environment.project_id)
                    .where(project_environments.c.name == environment.environment_name)
                ),
                "agent_id": environment.agent_id,
                "container_base_name": environment.container_base_name,
                "container_name": environment.container_name,
                "remark": environment.remark,
                "ports": environment.ports,
                "env": environment.env,
                "volumes": environment.volumes,
                "memory_limit_mb": int(environment.memory_limit_mb or 0),
                "cpu_limit": float(environment.cpu_limit or 0),
                "restart_policy": environment.restart_policy,
                "branch_tracking_enabled": environment.branch_tracking.enabled,
                "branch_match_operator": environment.branch_tracking.operator,
                "branch_match_values": environment.branch_tracking.branches,
                "updated_at": environment.updated_at,
            }
            if values["project_environment_id"] is None:
                raise KeyError("project environment not found")
            if existing_created_at is None:
                session.execute(
                    service_environments.insert().values(
                        id=environment.id,
                        created_at=environment.created_at,
                        **values,
                    )
                )
            else:
                environment.created_at = existing_created_at
                session.execute(
                    service_environments.update()
                    .where(service_environments.c.id == environment.id)
                    .values(**values)
                )
        return environment

    def delete_environment(self, service_environment_id: str) -> bool:
        with self.session_factory.begin() as session:
            exists = session.execute(
                select(service_environments.c.id).where(
                    service_environments.c.id == service_environment_id
                )
            ).first()
            if not exists:
                return False
            session.execute(delete(service_environments).where(service_environments.c.id == service_environment_id))
            return True

    def count_by_project_environment(self, project_id: str, environment_name: str) -> int:
        with self.session_factory() as session:
            return int(
                session.execute(
                    select(func.count())
                    .select_from(
                        service_environments.join(
                            project_environments,
                            service_environments.c.project_environment_id
                            == project_environments.c.id,
                        )
                    )
                    .where(project_environments.c.project_id == project_id)
                    .where(project_environments.c.name == environment_name)
                ).scalar_one()
            )

    def _environment_networks(self, session, service_environment_id: str) -> List[ProjectNetwork]:
        stmt = (
            select(
                project_networks,
                project_environments.c.name.label("environment_name"),
                project_environment_networks.c.docker_name,
            )
            .select_from(
                service_environments.join(
                    service_networks,
                    service_environments.c.service_id
                    == service_networks.c.service_id,
                ).join(
                    project_networks,
                    service_networks.c.network_id == project_networks.c.id,
                ).join(
                    project_environment_networks,
                    (project_environment_networks.c.project_network_id == project_networks.c.id)
                    & (
                        project_environment_networks.c.project_environment_id
                        == service_environments.c.project_environment_id
                    ),
                ).join(
                    project_environments,
                    project_environment_networks.c.project_environment_id
                    == project_environments.c.id,
                )
            )
            .where(service_environments.c.id == service_environment_id)
            .order_by(service_networks.c.position)
        )
        return [self._network(row) for row in session.execute(stmt).mappings().all()]

    def _network(self, row) -> ProjectNetwork:
        return ProjectNetwork(
            id=row["id"],
            project_id=row["project_id"],
            name=row["name"],
            docker_name=row["docker_name"],
            environment_name=row.get("environment_name") or "production",
            driver=row["driver"] or "bridge",
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _environment_statement():
        return select(
            service_environments,
            services.c.project_id.label("project_id"),
            project_environments.c.name.label("environment_name"),
        ).select_from(
            service_environments.join(
                services,
                service_environments.c.service_id == services.c.id,
            ).join(
                project_environments,
                service_environments.c.project_environment_id
                == project_environments.c.id,
            )
        )

    def _environment(self, row, networks: List[ProjectNetwork]) -> ServiceEnvironment:
        return ServiceEnvironment(
            id=row["id"],
            project_id=row["project_id"],
            service_id=row["service_id"],
            environment_name=row["environment_name"],
            agent_id=row["agent_id"],
            container_base_name=row["container_base_name"],
            container_name=row["container_name"],
            remark=row["remark"] or "",
            ports=list(row["ports"] or []),
            env=[dict(variable) for variable in (row["env"] or [])],
            volumes=list(row["volumes"] or []),
            network_ids=[network.id for network in networks],
            networks=networks,
            memory_limit_mb=int(row["memory_limit_mb"] or 0),
            cpu_limit=float(row["cpu_limit"] or 0),
            restart_policy=row["restart_policy"] or "unless-stopped",
            branch_tracking=BranchTracking(
                enabled=bool(row.get("branch_tracking_enabled") or False),
                operator=row.get("branch_match_operator") or "is",
                branches=list(row.get("branch_match_values") or []),
            ),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
