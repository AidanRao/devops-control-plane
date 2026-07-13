from __future__ import annotations

import uuid
from typing import List, Optional, Protocol

from sqlalchemy import delete, func, select

from .domain import DockerService, ServiceEnvironment
from .models import service_environment_networks, service_environments, service_networks, services
from ..projects.domain import ProjectNetwork
from ..projects.models import project_networks
from ...shared.utils import utcnow

class ServiceRepository(Protocol):
    def list_services(self, project_id: Optional[str] = None) -> List[DockerService]:
        ...

    def get_service(self, service_id: str) -> Optional[DockerService]:
        ...

    def save_service(self, service: DockerService) -> DockerService:
        ...

    def delete_service(self, service_id: str) -> bool:
        ...


class ServiceEnvironmentRepository(Protocol):
    def list_environments(self, service_id: str) -> List[ServiceEnvironment]:
        ...

    def list_enabled(self) -> List[ServiceEnvironment]:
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

    def save_service(self, service: DockerService) -> DockerService:
        service.updated_at = utcnow()
        with self.session_factory.begin() as session:
            existing_created_at = session.execute(
                select(services.c.created_at).where(services.c.id == service.id)
            ).scalar_one_or_none()
            values = {
                "project_id": service.project_id,
                "name": service.name,
                "default_agent_id": service.default_agent_id,
                "container_name": service.container_name,
                "image_repository_id": service.image_repository_id,
                "build_enabled": service.build_enabled,
                "build_agent_id": service.build_agent_id,
                "github_installation_id": service.github_installation_id,
                "github_repository_id": service.github_repository_id,
                "github_repository_full_name": service.github_repository_full_name,
                "default_git_branch": service.default_git_branch,
                "dockerfile_path": service.dockerfile_path,
                "build_context_dir": service.build_context_dir,
                "multi_platform_build_enabled": service.multi_platform_build_enabled,
                "build_platforms": service.build_platforms,
                "build_timeout_minutes": service.build_timeout_minutes,
                "ports": service.ports,
                "env": service.env,
                "volumes": service.volumes,
                "memory_limit_mb": int(service.memory_limit_mb or 1024),
                "cpu_limit": float(service.cpu_limit or 2),
                "restart_policy": service.restart_policy,
                "health_check_port": service.health_check_port,
                "health_check_path": service.health_check_path,
                "health_check_timeout_seconds": service.health_check_timeout_seconds,
                "health_check_interval_seconds": service.health_check_interval_seconds,
                "health_check_retries": service.health_check_retries,
                "updated_at": service.updated_at,
            }
            if existing_created_at is None:
                session.execute(
                    services.insert().values(
                        id=service.id,
                        created_at=service.created_at,
                        **values,
                    )
                )
            else:
                service.created_at = existing_created_at
                session.execute(
                    services.update()
                    .where(services.c.id == service.id)
                    .values(**values)
                )
            session.execute(delete(service_networks).where(service_networks.c.service_id == service.id))
            for position, network_id in enumerate(service.network_ids):
                session.execute(
                    service_networks.insert().values(
                        service_id=service.id,
                        network_id=network_id,
                        position=position,
                    )
                )
        return service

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
            select(project_networks)
            .select_from(
                service_networks.join(
                    project_networks,
                    service_networks.c.network_id == project_networks.c.id,
                )
            )
            .where(service_networks.c.service_id == service_id)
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
            default_agent_id=row["default_agent_id"],
            container_name=row["container_name"],
            image_repository_id=row["image_repository_id"],
            build_enabled=bool(row["build_enabled"]),
            build_agent_id=row["build_agent_id"] or "",
            github_installation_id=int(row.get("github_installation_id") or 0),
            github_repository_id=int(row.get("github_repository_id") or 0),
            github_repository_full_name=row.get("github_repository_full_name") or "",
            default_git_branch=row.get("default_git_branch") or "main",
            dockerfile_path=row.get("dockerfile_path") or "Dockerfile",
            build_context_dir=row["build_context_dir"] or ".",
            multi_platform_build_enabled=bool(row.get("multi_platform_build_enabled") or False),
            build_platforms=list(row.get("build_platforms") or []),
            build_timeout_minutes=int(row.get("build_timeout_minutes") or 10),
            ports=list(row["ports"] or []),
            env=[dict(variable) for variable in (row["env"] or [])],
            volumes=list(row["volumes"] or []),
            network_ids=[network.id for network in networks],
            networks=networks,
            memory_limit_mb=int(row.get("memory_limit_mb") or 0),
            cpu_limit=float(row.get("cpu_limit") or 0),
            restart_policy=row["restart_policy"] or "unless-stopped",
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
            select(service_environments)
            .where(service_environments.c.service_id == service_id)
            .order_by(service_environments.c.environment_name)
        )
        with self.session_factory() as session:
            rows = session.execute(stmt).mappings().all()
            return [self._environment(row, self._environment_networks(session, row["id"])) for row in rows]

    def list_enabled(self) -> List[ServiceEnvironment]:
        stmt = (
            select(service_environments)
            .where(service_environments.c.enabled.is_(True))
            .order_by(service_environments.c.project_id, service_environments.c.created_at)
        )
        with self.session_factory() as session:
            rows = session.execute(stmt).mappings().all()
            return [self._environment(row, self._environment_networks(session, row["id"])) for row in rows]

    def get_environment(self, service_id: str, environment_name: str) -> Optional[ServiceEnvironment]:
        with self.session_factory() as session:
            row = session.execute(
                select(service_environments)
                .where(service_environments.c.service_id == service_id)
                .where(service_environments.c.environment_name == environment_name)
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
                "project_id": environment.project_id,
                "service_id": environment.service_id,
                "environment_name": environment.environment_name,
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
                "enabled": bool(environment.enabled),
                "updated_at": environment.updated_at,
            }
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
            session.execute(
                delete(service_environment_networks).where(
                    service_environment_networks.c.service_environment_id == environment.id
                )
            )
            for position, network_id in enumerate(environment.network_ids):
                session.execute(
                    service_environment_networks.insert().values(
                        service_environment_id=environment.id,
                        network_id=network_id,
                        position=position,
                    )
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
            session.execute(
                delete(service_environment_networks).where(
                    service_environment_networks.c.service_environment_id == service_environment_id
                )
            )
            session.execute(delete(service_environments).where(service_environments.c.id == service_environment_id))
            return True

    def count_by_project_environment(self, project_id: str, environment_name: str) -> int:
        with self.session_factory() as session:
            return int(
                session.execute(
                    select(func.count())
                    .select_from(service_environments)
                    .where(service_environments.c.project_id == project_id)
                    .where(service_environments.c.environment_name == environment_name)
                ).scalar_one()
            )

    def _environment_networks(self, session, service_environment_id: str) -> List[ProjectNetwork]:
        stmt = (
            select(project_networks)
            .select_from(
                service_environment_networks.join(
                    project_networks,
                    service_environment_networks.c.network_id == project_networks.c.id,
                )
            )
            .where(service_environment_networks.c.service_environment_id == service_environment_id)
            .order_by(service_environment_networks.c.position)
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
            enabled=bool(row["enabled"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
