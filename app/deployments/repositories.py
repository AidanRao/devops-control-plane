from __future__ import annotations

import uuid
from typing import List, Optional, Protocol

from sqlalchemy import delete, func, select

from ..db.schema import (
    deployment_steps,
    deployments,
    image_build_steps,
    image_builds,
    project_environments,
    project_networks,
    projects,
    service_networks,
    service_environment_networks,
    service_environments,
    services,
)
from .domain import (
    Deployment,
    DeploymentStep,
    DockerService,
    ImageBuild,
    ImageBuildStep,
    Project,
    ProjectEnvironment,
    ProjectNetwork,
    ServiceEnvironment,
    utcnow,
)


class ProjectRepository(Protocol):
    def list_projects(self) -> List[Project]:
        ...

    def get_project(self, project_id: str) -> Optional[Project]:
        ...

    def save_project(self, project: Project) -> Project:
        ...

    def delete_project(self, project_id: str) -> bool:
        ...


class ProjectEnvironmentRepository(Protocol):
    def list_environments(self, project_id: str) -> List[ProjectEnvironment]:
        ...

    def get_environment(self, project_id: str, name: str) -> Optional[ProjectEnvironment]:
        ...

    def get_default_environment(self, project_id: str) -> Optional[ProjectEnvironment]:
        ...

    def save_environment(self, environment: ProjectEnvironment) -> ProjectEnvironment:
        ...

    def delete_environment(self, project_id: str, name: str) -> bool:
        ...


class ProjectNetworkRepository(Protocol):
    def list_networks(self, project_id: str) -> List[ProjectNetwork]:
        ...

    def list_logical_names(self, project_id: str) -> List[str]:
        ...

    def list_networks_for_environment(self, project_id: str, environment_name: str) -> List[ProjectNetwork]:
        ...

    def get_network(self, network_id: str) -> Optional[ProjectNetwork]:
        ...

    def find_by_logical_name(
        self,
        project_id: str,
        environment_name: str,
        name: str,
    ) -> Optional[ProjectNetwork]:
        ...

    def find_by_docker_name(self, docker_name: str) -> Optional[ProjectNetwork]:
        ...

    def save_network(self, network: ProjectNetwork) -> ProjectNetwork:
        ...

    def delete_network(self, network_id: str) -> bool:
        ...

    def count_services(self, network_id: str) -> int:
        ...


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
        status: str = "Pending",
    ) -> Deployment:
        ...

    def find_active(self, target_agent_id: str, container_name: str) -> Optional[Deployment]:
        ...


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
        build_context_dir: str,
        image_tag: str,
        resolved_image: str,
        multi_platform_build_enabled: bool = False,
        build_platforms: Optional[List[str]] = None,
        build_timeout_minutes: int = 10,
        build_number: int = 0,
        commit_sha: str = "",
        trigger_type: str = "Manual",
        trigger_ref: str = "",
        trigger_payload: Optional[dict] = None,
        status: str = "Pending",
    ) -> ImageBuild:
        ...

    def find_active(self, agent_id: str, service_id: str) -> Optional[ImageBuild]:
        ...

    def max_build_number(self, service_id: str) -> int:
        ...


class PostgresProjectRepository:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def list_projects(self) -> List[Project]:
        with self.session_factory() as session:
            rows = session.execute(select(projects).order_by(projects.c.created_at)).mappings().all()
            return [self._project(row) for row in rows]

    def get_project(self, project_id: str) -> Optional[Project]:
        with self.session_factory() as session:
            row = session.execute(
                select(projects).where(projects.c.id == project_id)
            ).mappings().first()
            return self._project(row) if row else None

    def save_project(self, project: Project) -> Project:
        project.updated_at = utcnow()
        with self.session_factory.begin() as session:
            session.execute(delete(projects).where(projects.c.id == project.id))
            session.execute(
                projects.insert().values(
                    id=project.id,
                    name=project.name,
                    slug=project.slug,
                    description=project.description,
                    created_at=project.created_at,
                    updated_at=project.updated_at,
                )
            )
        return project

    def delete_project(self, project_id: str) -> bool:
        with self.session_factory.begin() as session:
            exists = session.execute(
                select(projects.c.id).where(projects.c.id == project_id)
            ).first()
            if not exists:
                return False
            session.execute(delete(projects).where(projects.c.id == project_id))
            return True

    def _project(self, row) -> Project:
        return Project(
            id=row["id"],
            name=row["name"],
            slug=row["slug"],
            description=row["description"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )


class PostgresProjectEnvironmentRepository:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def list_environments(self, project_id: str) -> List[ProjectEnvironment]:
        stmt = (
            select(project_environments)
            .where(project_environments.c.project_id == project_id)
            .order_by(project_environments.c.is_default.desc(), project_environments.c.name)
        )
        with self.session_factory() as session:
            rows = session.execute(stmt).mappings().all()
            return [self._environment(row) for row in rows]

    def get_environment(self, project_id: str, name: str) -> Optional[ProjectEnvironment]:
        with self.session_factory() as session:
            row = session.execute(
                select(project_environments)
                .where(project_environments.c.project_id == project_id)
                .where(project_environments.c.name == name)
            ).mappings().first()
            return self._environment(row) if row else None

    def get_default_environment(self, project_id: str) -> Optional[ProjectEnvironment]:
        with self.session_factory() as session:
            row = session.execute(
                select(project_environments)
                .where(project_environments.c.project_id == project_id)
                .where(project_environments.c.is_default.is_(True))
            ).mappings().first()
            return self._environment(row) if row else None

    def save_environment(self, environment: ProjectEnvironment) -> ProjectEnvironment:
        environment.updated_at = utcnow()
        with self.session_factory.begin() as session:
            existing_created_at = session.execute(
                select(project_environments.c.created_at).where(
                    project_environments.c.id == environment.id
                )
            ).scalar_one_or_none()
            if environment.is_default:
                session.execute(
                    project_environments.update()
                    .where(project_environments.c.project_id == environment.project_id)
                    .values(is_default=False)
                )
            values = {
                "project_id": environment.project_id,
                "name": environment.name,
                "is_default": environment.is_default,
                "updated_at": environment.updated_at,
            }
            if existing_created_at is None:
                session.execute(
                    project_environments.insert().values(
                        id=environment.id,
                        created_at=environment.created_at,
                        **values,
                    )
                )
            else:
                environment.created_at = existing_created_at
                session.execute(
                    project_environments.update()
                    .where(project_environments.c.id == environment.id)
                    .values(**values)
                )
        return environment

    def delete_environment(self, project_id: str, name: str) -> bool:
        with self.session_factory.begin() as session:
            exists = session.execute(
                select(project_environments.c.id)
                .where(project_environments.c.project_id == project_id)
                .where(project_environments.c.name == name)
            ).first()
            if not exists:
                return False
            session.execute(
                delete(project_environments)
                .where(project_environments.c.project_id == project_id)
                .where(project_environments.c.name == name)
            )
            return True

    def _environment(self, row) -> ProjectEnvironment:
        return ProjectEnvironment(
            id=row["id"],
            project_id=row["project_id"],
            name=row["name"],
            is_default=bool(row["is_default"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )


class PostgresProjectNetworkRepository:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def list_networks(self, project_id: str) -> List[ProjectNetwork]:
        stmt = (
            select(project_networks)
            .where(project_networks.c.project_id == project_id)
            .order_by(project_networks.c.name, project_networks.c.environment_name)
        )
        with self.session_factory() as session:
            rows = session.execute(stmt).mappings().all()
            return [self._network(row) for row in rows]

    def list_logical_names(self, project_id: str) -> List[str]:
        with self.session_factory() as session:
            rows = session.execute(
                select(project_networks.c.name)
                .where(project_networks.c.project_id == project_id)
                .distinct()
                .order_by(project_networks.c.name)
            ).all()
            return [row[0] for row in rows]

    def list_networks_for_environment(self, project_id: str, environment_name: str) -> List[ProjectNetwork]:
        stmt = (
            select(project_networks)
            .where(project_networks.c.project_id == project_id)
            .where(project_networks.c.environment_name == environment_name)
            .order_by(project_networks.c.name)
        )
        with self.session_factory() as session:
            rows = session.execute(stmt).mappings().all()
            return [self._network(row) for row in rows]

    def get_network(self, network_id: str) -> Optional[ProjectNetwork]:
        with self.session_factory() as session:
            row = session.execute(
                select(project_networks).where(project_networks.c.id == network_id)
            ).mappings().first()
            return self._network(row) if row else None

    def find_by_logical_name(
        self,
        project_id: str,
        environment_name: str,
        name: str,
    ) -> Optional[ProjectNetwork]:
        with self.session_factory() as session:
            row = session.execute(
                select(project_networks)
                .where(project_networks.c.project_id == project_id)
                .where(project_networks.c.environment_name == environment_name)
                .where(project_networks.c.name == name)
            ).mappings().first()
            return self._network(row) if row else None

    def find_by_docker_name(self, docker_name: str) -> Optional[ProjectNetwork]:
        with self.session_factory() as session:
            row = session.execute(
                select(project_networks).where(project_networks.c.docker_name == docker_name)
            ).mappings().first()
            return self._network(row) if row else None

    def save_network(self, network: ProjectNetwork) -> ProjectNetwork:
        network.updated_at = utcnow()
        with self.session_factory.begin() as session:
            existing_created_at = session.execute(
                select(project_networks.c.created_at).where(project_networks.c.id == network.id)
            ).scalar_one_or_none()
            values = {
                "project_id": network.project_id,
                "environment_name": network.environment_name,
                "name": network.name,
                "docker_name": network.docker_name,
                "driver": network.driver,
                "updated_at": network.updated_at,
            }
            if existing_created_at is None:
                session.execute(
                    project_networks.insert().values(
                        id=network.id,
                        created_at=network.created_at,
                        **values,
                    )
                )
            else:
                network.created_at = existing_created_at
                session.execute(
                    project_networks.update()
                    .where(project_networks.c.id == network.id)
                    .values(**values)
                )
        return network

    def delete_network(self, network_id: str) -> bool:
        with self.session_factory.begin() as session:
            exists = session.execute(
                select(project_networks.c.id).where(project_networks.c.id == network_id)
            ).first()
            if not exists:
                return False
            session.execute(delete(project_networks).where(project_networks.c.id == network_id))
            return True

    def count_services(self, network_id: str) -> int:
        with self.session_factory() as session:
            return int(
                session.execute(
                    select(func.count())
                    .select_from(service_networks)
                    .where(service_networks.c.network_id == network_id)
                ).scalar_one()
            )

    def _network(self, row) -> ProjectNetwork:
        return ProjectNetwork(
            id=row["id"],
            project_id=row["project_id"],
            name=row["name"],
            docker_name=row["docker_name"],
            environment_name=row.get("environment_name") or "dev",
            driver=row["driver"] or "bridge",
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )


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
            environment_name=row.get("environment_name") or "dev",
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
            env=dict(row["env"] or {}),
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
            environment_name=row.get("environment_name") or "dev",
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
            env=dict(row["env"] or {}),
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
            environment_name=row.get("environment_name") or "dev",
            target_agent_id=row["target_agent_id"],
            container_name=row["container_name"],
            image_tag=row["image_tag"],
            resolved_image=row["resolved_image"],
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
        stmt = select(image_builds).order_by(image_builds.c.created_at.desc())
        if project_id is not None:
            stmt = stmt.where(image_builds.c.project_id == project_id)
        if service_id is not None:
            stmt = stmt.where(image_builds.c.service_id == service_id)
        if offset:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)
        with self.session_factory() as session:
            rows = session.execute(stmt).mappings().all()
            return [self._build_with_steps(session, row) for row in rows]

    def count_builds(
        self,
        project_id: Optional[str] = None,
        service_id: Optional[str] = None,
    ) -> int:
        stmt = select(func.count()).select_from(image_builds)
        if project_id is not None:
            stmt = stmt.where(image_builds.c.project_id == project_id)
        if service_id is not None:
            stmt = stmt.where(image_builds.c.service_id == service_id)
        with self.session_factory() as session:
            return int(session.execute(stmt).scalar_one())

    def get_build(self, build_id: str) -> Optional[ImageBuild]:
        with self.session_factory() as session:
            row = session.execute(
                select(image_builds).where(image_builds.c.id == build_id)
            ).mappings().first()
            return self._build_with_steps(session, row) if row else None

    def save_build(self, build: ImageBuild) -> ImageBuild:
        build.updated_at = utcnow()
        with self.session_factory.begin() as session:
            session.execute(delete(image_build_steps).where(image_build_steps.c.build_id == build.id))
            session.execute(delete(image_builds).where(image_builds.c.id == build.id))
            session.execute(
                image_builds.insert().values(
                    id=build.id,
                    project_id=build.project_id,
                    service_id=build.service_id,
                    agent_id=build.agent_id,
                    git_repository=build.git_repository,
                    git_branch=build.git_branch,
                    build_context_dir=build.build_context_dir,
                    image_tag=build.image_tag,
                    resolved_image=build.resolved_image,
                    multi_platform_build_enabled=build.multi_platform_build_enabled,
                    build_platforms=build.build_platforms,
                    build_timeout_minutes=build.build_timeout_minutes,
                    build_number=int(build.build_number),
                    commit_sha=build.commit_sha,
                    trigger_type=build.trigger_type,
                    trigger_ref=build.trigger_ref,
                    trigger_payload=dict(build.trigger_payload or {}),
                    status=build.status,
                    created_at=build.created_at,
                    updated_at=build.updated_at,
                    started_at=build.started_at,
                    finished_at=build.finished_at,
                )
            )
            for step in build.steps:
                session.execute(
                    image_build_steps.insert().values(
                        id=step.id,
                        build_id=step.build_id,
                        name=step.name,
                        status=step.status,
                        command=step.command,
                        stdout=step.stdout,
                        stderr=step.stderr,
                        started_at=step.started_at,
                        finished_at=step.finished_at,
                        exit_code=step.exit_code,
                    )
                )
        return build

    def create_build(
        self,
        project_id: str,
        service_id: str,
        agent_id: str,
        git_repository: str,
        git_branch: str,
        build_context_dir: str,
        image_tag: str,
        resolved_image: str,
        multi_platform_build_enabled: bool = False,
        build_platforms: Optional[List[str]] = None,
        build_timeout_minutes: int = 10,
        build_number: int = 0,
        commit_sha: str = "",
        trigger_type: str = "Manual",
        trigger_ref: str = "",
        trigger_payload: Optional[dict] = None,
        status: str = "Pending",
    ) -> ImageBuild:
        build = ImageBuild(
            id=str(uuid.uuid4()),
            project_id=project_id,
            service_id=service_id,
            agent_id=agent_id,
            git_repository=git_repository,
            git_branch=git_branch,
            build_context_dir=build_context_dir,
            image_tag=image_tag,
            resolved_image=resolved_image,
            multi_platform_build_enabled=multi_platform_build_enabled,
            build_platforms=list(build_platforms or []),
            build_timeout_minutes=build_timeout_minutes,
            build_number=build_number,
            commit_sha=commit_sha,
            trigger_type=trigger_type,
            trigger_ref=trigger_ref,
            trigger_payload=dict(trigger_payload or {}),
            status=status,
        )
        return self.save_build(build)

    def find_active(self, agent_id: str, service_id: str) -> Optional[ImageBuild]:
        with self.session_factory() as session:
            row = session.execute(
                select(image_builds)
                .where(image_builds.c.agent_id == agent_id)
                .where(image_builds.c.service_id == service_id)
                .where(image_builds.c.status.in_(["Pending", "Running"]))
            ).mappings().first()
            return self._build_with_steps(session, row) if row else None

    def max_build_number(self, service_id: str) -> int:
        with self.session_factory() as session:
            value = session.execute(
                select(func.max(image_builds.c.build_number)).where(
                    image_builds.c.service_id == service_id
                )
            ).scalar_one_or_none()
            return int(value or 0)

    def _build_with_steps(self, session, row) -> ImageBuild:
        step_rows = session.execute(
            select(image_build_steps)
            .where(image_build_steps.c.build_id == row["id"])
            .order_by(image_build_steps.c.started_at, image_build_steps.c.name)
        ).mappings().all()
        return ImageBuild(
            id=row["id"],
            project_id=row["project_id"],
            service_id=row["service_id"],
            agent_id=row["agent_id"],
            git_repository=row["git_repository"],
            git_branch=row["git_branch"],
            build_context_dir=row["build_context_dir"],
            image_tag=row["image_tag"],
            resolved_image=row["resolved_image"],
            multi_platform_build_enabled=bool(row.get("multi_platform_build_enabled") or False),
            build_platforms=list(row.get("build_platforms") or []),
            build_timeout_minutes=int(row.get("build_timeout_minutes") or 10),
            build_number=int(row.get("build_number") or 0),
            commit_sha=row.get("commit_sha") or "",
            trigger_type=row.get("trigger_type") or "Manual",
            trigger_ref=row.get("trigger_ref") or "",
            trigger_payload=dict(row.get("trigger_payload") or {}),
            status=row["status"],
            steps=[self._build_step(step_row) for step_row in step_rows],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
        )

    def _build_step(self, row) -> ImageBuildStep:
        return ImageBuildStep(
            id=row["id"],
            build_id=row["build_id"],
            name=row["name"],
            status=row["status"],
            command=row["command"] or "",
            stdout=row["stdout"] or "",
            stderr=row["stderr"] or "",
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            exit_code=row["exit_code"],
        )
