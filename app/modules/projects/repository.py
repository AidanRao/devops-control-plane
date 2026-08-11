from __future__ import annotations

import uuid
from typing import List, Optional, Protocol

from sqlalchemy import delete, func, select

from .domain import Project, ProjectEnvironment, ProjectNetwork, ProjectRole
from .models import (
    project_environment_networks,
    project_environments,
    project_networks,
    project_members,
    projects,
)
from ..services.models import service_networks
from ...shared.utils import utcnow

class ProjectRepository(Protocol):
    def list_projects(self) -> List[Project]:
        ...

    def list_projects_by_ids(self, project_ids: list[str]) -> List[Project]:
        ...

    def get_project(self, project_id: str) -> Optional[Project]:
        ...

    def create_project_with_owner(
        self, project: Project, environment: ProjectEnvironment, owner_user_id: str
    ) -> Project:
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

class PostgresProjectRepository:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def list_projects(self) -> List[Project]:
        with self.session_factory() as session:
            rows = session.execute(select(projects).order_by(projects.c.created_at)).mappings().all()
            return [self._project(row) for row in rows]

    def list_projects_by_ids(self, project_ids: list[str]) -> List[Project]:
        if not project_ids:
            return []
        with self.session_factory() as session:
            rows = session.execute(
                select(projects)
                .where(projects.c.id.in_(project_ids))
                .order_by(projects.c.created_at)
            ).mappings().all()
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
            exists = session.scalar(
                select(projects.c.id).where(projects.c.id == project.id)
            )
            values = {
                "name": project.name,
                "slug": project.slug,
                "description": project.description,
                "updated_at": project.updated_at,
            }
            if exists is None:
                session.execute(projects.insert().values(
                    id=project.id,
                    created_at=project.created_at,
                    **values,
                ))
            else:
                session.execute(
                    projects.update().where(projects.c.id == project.id).values(**values)
                )
        return project

    def create_project_with_owner(
        self, project: Project, environment: ProjectEnvironment, owner_user_id: str
    ) -> Project:
        now = utcnow()
        project.created_at = now
        project.updated_at = now
        environment.created_at = now
        environment.updated_at = now
        with self.session_factory.begin() as session:
            session.execute(
                projects.insert().values(
                    id=project.id,
                    name=project.name,
                    slug=project.slug,
                    description=project.description,
                    created_at=now,
                    updated_at=now,
                )
            )
            session.execute(
                project_environments.insert().values(
                    id=environment.id,
                    project_id=project.id,
                    name=environment.name,
                    created_at=now,
                    updated_at=now,
                )
            )
            session.execute(
                project_members.insert().values(
                    project_id=project.id,
                    user_id=owner_user_id,
                    role=ProjectRole.OWNER.value,
                    created_at=now,
                    updated_at=now,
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
            .order_by(
                (project_environments.c.name == "production").desc(),
                project_environments.c.name,
            )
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
                .where(project_environments.c.name == "production")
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
            values = {
                "project_id": environment.project_id,
                "name": environment.name,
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
            is_default=row["name"] == "production",
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )


class PostgresProjectNetworkRepository:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def list_networks(self, project_id: str) -> List[ProjectNetwork]:
        stmt = (
            self._resolved_network_statement()
            .where(project_networks.c.project_id == project_id)
            .where(project_environments.c.name == "production")
            .order_by(project_networks.c.name)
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
            self._resolved_network_statement()
            .where(project_networks.c.project_id == project_id)
            .where(project_environments.c.name == environment_name)
            .order_by(project_networks.c.name)
        )
        with self.session_factory() as session:
            rows = session.execute(stmt).mappings().all()
            return [self._network(row) for row in rows]

    def get_network(self, network_id: str) -> Optional[ProjectNetwork]:
        with self.session_factory() as session:
            row = session.execute(
                self._resolved_network_statement()
                .where(project_networks.c.id == network_id)
                .order_by(
                    (project_environments.c.name == "production").desc(),
                    project_environments.c.name,
                )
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
                self._resolved_network_statement()
                .where(project_networks.c.project_id == project_id)
                .where(project_networks.c.name == name)
                .where(project_environments.c.name == environment_name)
            ).mappings().first()
            return self._network(row) if row else None

    def find_by_docker_name(self, docker_name: str) -> Optional[ProjectNetwork]:
        with self.session_factory() as session:
            row = session.execute(
                self._resolved_network_statement().where(
                    project_environment_networks.c.docker_name == docker_name
                )
            ).mappings().first()
            return self._network(row) if row else None

    def save_network(self, network: ProjectNetwork) -> ProjectNetwork:
        network.updated_at = utcnow()
        with self.session_factory.begin() as session:
            existing = session.execute(
                select(project_networks.c.id, project_networks.c.created_at)
                .where(project_networks.c.project_id == network.project_id)
                .where(project_networks.c.name == network.name)
            ).mappings().one_or_none()
            if existing is None:
                existing = session.execute(
                    select(project_networks.c.id, project_networks.c.created_at)
                    .where(project_networks.c.id == network.id)
                ).mappings().one_or_none()
            values = {
                "project_id": network.project_id,
                "name": network.name,
                "driver": network.driver,
                "updated_at": network.updated_at,
            }
            if existing is None:
                session.execute(
                    project_networks.insert().values(
                        id=network.id,
                        created_at=network.created_at,
                        **values,
                    )
                )
            else:
                network.id = str(existing["id"])
                network.created_at = existing["created_at"]
                session.execute(
                    project_networks.update()
                    .where(project_networks.c.id == network.id)
                    .values(**values)
                )
            environment_id = session.scalar(
                select(project_environments.c.id)
                .where(project_environments.c.project_id == network.project_id)
                .where(project_environments.c.name == network.environment_name)
            )
            if environment_id is None:
                raise KeyError("project environment not found")
            binding_values = {
                "docker_name": network.docker_name,
                "updated_at": network.updated_at,
            }
            binding = session.execute(
                select(project_environment_networks.c.created_at).where(
                    project_environment_networks.c.project_environment_id == environment_id,
                    project_environment_networks.c.project_network_id == network.id,
                )
            ).scalar_one_or_none()
            if binding is None:
                session.execute(
                    project_environment_networks.insert().values(
                        project_environment_id=environment_id,
                        project_network_id=network.id,
                        created_at=network.created_at,
                        **binding_values,
                    )
                )
            else:
                session.execute(
                    project_environment_networks.update()
                    .where(
                        project_environment_networks.c.project_environment_id == environment_id,
                        project_environment_networks.c.project_network_id == network.id,
                    )
                    .values(**binding_values)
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
            environment_name=row["environment_name"],
            driver=row["driver"] or "bridge",
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _resolved_network_statement():
        return select(
            project_networks,
            project_environments.c.name.label("environment_name"),
            project_environment_networks.c.docker_name,
        ).select_from(
            project_networks.join(
                project_environment_networks,
                project_networks.c.id
                == project_environment_networks.c.project_network_id,
            ).join(
                project_environments,
                project_environment_networks.c.project_environment_id
                == project_environments.c.id,
            )
        )
