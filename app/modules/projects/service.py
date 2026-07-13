from __future__ import annotations

import uuid
import re
from typing import TYPE_CHECKING, Callable, Dict, List, Mapping, Optional

import yaml

from ..image_builds.domain import SUPPORTED_BUILD_PLATFORMS
from .domain import Project, ProjectEnvironment, ProjectNetwork
from .repository import ProjectEnvironmentRepository, ProjectNetworkRepository, ProjectRepository
from ..services.repository import ServiceEnvironmentRepository
from ...shared.utils import utcnow

if TYPE_CHECKING:
    from ..image_registries.service import ImageRegistryService
from ..services.service import make_network_docker_name, slugify_name


class ProjectService:
    def __init__(
        self,
        repository: ProjectRepository,
        environment_repository: ProjectEnvironmentRepository,
    ) -> None:
        self.repository = repository
        self.environment_repository = environment_repository

    def list_projects(self) -> List[Project]:
        return self.repository.list_projects()

    def get_project(self, project_id: str) -> Optional[Project]:
        return self.repository.get_project(project_id)

    def create_project(self, name: str, description: str = "") -> Project:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("project name is required")
        project = Project(
            id=str(uuid.uuid4()),
            name=clean_name,
            slug=slugify_name(clean_name),
            description=description.strip(),
        )
        saved = self.repository.save_project(project)
        self.environment_repository.save_environment(
            ProjectEnvironment(
                id=str(uuid.uuid4()),
                project_id=saved.id,
                name="production",
                is_default=True,
            )
        )
        return saved

    def update_project(
        self,
        project_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
    ) -> Project:
        project = self.repository.get_project(project_id)
        if project is None:
            raise KeyError("project not found")
        if name is not None:
            clean_name = name.strip()
            if not clean_name:
                raise ValueError("project name is required")
            project.name = clean_name
        if description is not None:
            project.description = description.strip()
        return self.repository.save_project(project)

    def delete_project(self, project_id: str) -> bool:
        return self.repository.delete_project(project_id)


class ProjectEnvironmentService:
    def __init__(
        self,
        repository: ProjectEnvironmentRepository,
        project_repository: ProjectRepository,
        on_environment_created: Callable[[str, str], None] | None = None,
    ) -> None:
        self.repository = repository
        self.project_repository = project_repository
        self.on_environment_created = on_environment_created

    def list_environments(self, project_id: str) -> List[ProjectEnvironment]:
        self._require_project(project_id)
        return self.repository.list_environments(project_id)

    def get_default_environment(self, project_id: str) -> ProjectEnvironment:
        self._require_project(project_id)
        environment = self.repository.get_default_environment(project_id)
        if environment is None:
            raise ValueError("project default environment is required")
        return environment

    def create_environment(self, project_id: str, name: str) -> ProjectEnvironment:
        self._require_project(project_id)
        clean_name = slugify_name(name)
        if self.repository.get_environment(project_id, clean_name) is not None:
            raise ValueError("project environment already exists")
        saved = self.repository.save_environment(
            ProjectEnvironment(
                id=str(uuid.uuid4()),
                project_id=project_id,
                name=clean_name,
                is_default=False,
            )
        )
        if self.on_environment_created is not None:
            self.on_environment_created(project_id, saved.name)
        return saved

    def set_default_environment(self, project_id: str, name: str) -> ProjectEnvironment:
        self._require_project(project_id)
        environment = self.repository.get_environment(project_id, slugify_name(name))
        if environment is None:
            raise KeyError("project environment not found")
        if environment.name != "production":
            raise ValueError("production is the fixed default environment")
        environment.is_default = True
        return self.repository.save_environment(environment)

    def delete_environment(self, project_id: str, name: str) -> bool:
        environment = self.repository.get_environment(project_id, slugify_name(name))
        if environment is None:
            return False
        if environment.name == "production":
            raise ValueError("production environment cannot be deleted")
        return self.repository.delete_environment(project_id, environment.name)

    def _require_project(self, project_id: str) -> None:
        if self.project_repository.get_project(project_id) is None:
            raise KeyError("project not found")


class ProjectNetworkService:
    def __init__(
        self,
        repository: ProjectNetworkRepository,
        project_repository: ProjectRepository,
        environment_repository: ProjectEnvironmentRepository | None = None,
    ) -> None:
        self.repository = repository
        self.project_repository = project_repository
        self.environment_repository = environment_repository

    def list_networks(self, project_id: str) -> List[ProjectNetwork]:
        self._require_project(project_id)
        return self.repository.list_networks(project_id)

    def get_network(self, project_id: str, network_id: str) -> Optional[ProjectNetwork]:
        network = self.repository.get_network(network_id)
        if network is None or network.project_id != project_id:
            return None
        return network

    def create_network(self, project_id: str, name: str, docker_name: str | None = None):
        project = self._require_project(project_id)
        if docker_name is not None:
            network = ProjectNetwork(
                id=str(uuid.uuid4()),
                project_id=project_id,
                name=self._clean_name(name),
                docker_name=self._clean_docker_name(docker_name),
                environment_name="production",
                driver="bridge",
            )
            self._ensure_docker_name_available(network.docker_name)
            return self.repository.save_network(network)
        if self.environment_repository is None:
            raise ValueError("project environment repository is required")
        clean_name = slugify_name(name)
        environments = self.environment_repository.list_environments(project_id)
        if not environments:
            raise ValueError("project environment is required")
        created: List[ProjectNetwork] = []
        for environment in environments:
            if self.repository.find_by_logical_name(project_id, environment.name, clean_name) is not None:
                raise ValueError("project network already exists")
            network = ProjectNetwork(
                id=str(uuid.uuid4()),
                project_id=project_id,
                environment_name=environment.name,
                name=clean_name,
                docker_name=make_network_docker_name(project.slug, environment.name, clean_name),
                driver="bridge",
            )
            created.append(self.repository.save_network(network))
        return created

    def ensure_environment_networks(self, project_id: str, environment_name: str) -> None:
        project = self._require_project(project_id)
        for name in self.repository.list_logical_names(project_id):
            if self.repository.find_by_logical_name(project_id, environment_name, name) is not None:
                continue
            self.repository.save_network(
                ProjectNetwork(
                    id=str(uuid.uuid4()),
                    project_id=project_id,
                    environment_name=environment_name,
                    name=name,
                    docker_name=make_network_docker_name(project.slug, environment_name, name),
                    driver="bridge",
                )
            )

    def create_legacy_network(self, project_id: str, name: str, docker_name: str) -> ProjectNetwork:
        self._require_project(project_id)
        network = ProjectNetwork(
            id=str(uuid.uuid4()),
            project_id=project_id,
            name=self._clean_name(name),
            docker_name=self._clean_docker_name(docker_name),
            environment_name="production",
            driver="bridge",
        )
        self._ensure_docker_name_available(network.docker_name)
        return self.repository.save_network(network)

    def update_network(
        self,
        project_id: str,
        network_id: str,
        name: str,
        docker_name: str,
    ) -> ProjectNetwork:
        network = self.get_network(project_id, network_id)
        if network is None:
            raise KeyError("project network not found")
        next_docker_name = self._clean_docker_name(docker_name)
        existing = self.repository.find_by_docker_name(next_docker_name)
        if existing is not None and existing.id != network.id:
            raise ValueError("docker network name already exists")
        network.name = self._clean_name(name)
        network.docker_name = next_docker_name
        network.driver = "bridge"
        return self.repository.save_network(network)

    def delete_network(self, project_id: str, network_id: str) -> bool:
        network = self.get_network(project_id, network_id)
        if network is None:
            return False
        if self.repository.count_services(network.id):
            raise ValueError("project network is used by service")
        return self.repository.delete_network(network.id)

    def _require_project(self, project_id: str) -> Project:
        project = self.project_repository.get_project(project_id)
        if project is None:
            raise KeyError("project not found")
        return project

    def _clean_name(self, value: str) -> str:
        clean = str(value or "").strip()
        if not clean:
            raise ValueError("network name is required")
        return clean

    def _clean_docker_name(self, value: str) -> str:
        clean = str(value or "").strip()
        if not clean:
            raise ValueError("docker network name is required")
        return clean

    def _ensure_docker_name_available(self, docker_name: str) -> None:
        if self.repository.find_by_docker_name(docker_name) is not None:
            raise ValueError("docker network name already exists")



