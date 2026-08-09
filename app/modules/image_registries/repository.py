from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional, Protocol

from sqlalchemy import delete, func, select

from .models import image_namespaces, image_registries, image_repositories, image_tags
from ..projects.models import projects
from ..services.models import services
from .domain import (
    AssociatedService,
    ImageNamespace,
    ImagePlatformMetadata,
    ImageRegistry,
    ImageRepository,
    ImageTag,
    ImageTagMetadata,
    utcnow,
)


class ImageRegistryRepository(Protocol):
    def list_registries(self) -> list[ImageRegistry]: ...
    def get_registry(self, registry_id: str) -> Optional[ImageRegistry]: ...
    def save_registry(self, registry: ImageRegistry) -> ImageRegistry: ...
    def list_namespaces(self, registry_id: str) -> list[ImageNamespace]: ...
    def get_namespace(self, namespace_id: str) -> Optional[ImageNamespace]: ...
    def save_namespace(self, namespace: ImageNamespace) -> ImageNamespace: ...
    def delete_namespace(self, namespace_id: str) -> bool: ...
    def update_namespace_health(
        self,
        namespace_id: str,
        is_healthy: bool,
        checked_at: datetime,
    ) -> None: ...
    def count_repositories(self, namespace_id: str) -> int: ...
    def save_repository(
        self,
        namespace_id: str,
        name: str,
        repository_id: str | None = None,
        remark: str | None = None,
        is_healthy: bool = True,
        last_checked_at: datetime | None = None,
    ) -> ImageRepository: ...
    def list_repositories(self, registry_id: str | None = None) -> list[ImageRepository]: ...
    def get_repository(self, repository_id: str) -> Optional[ImageRepository]: ...
    def find_repository(self, registry_url: str, namespace: str, name: str) -> Optional[ImageRepository]: ...
    def list_associated_services(self, repository_id: str) -> list[AssociatedService]: ...
    def update_repository_health(
        self,
        repository_id: str,
        is_healthy: bool,
        checked_at: datetime,
    ) -> None: ...
    def delete_repository(self, repository_id: str) -> bool: ...
    def replace_tags(self, repository_id: str, tags: list[ImageTagMetadata]) -> list[ImageTag]: ...
    def list_tags(self, repository_id: str) -> list[ImageTag]: ...


class PostgresImageRegistryRepository:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def list_registries(self) -> list[ImageRegistry]:
        with self.session_factory() as session:
            rows = session.execute(
                select(image_registries).order_by(image_registries.c.created_at)
            ).mappings().all()
            return [self._registry(row) for row in rows]

    def get_registry(self, registry_id: str) -> Optional[ImageRegistry]:
        with self.session_factory() as session:
            row = session.execute(
                select(image_registries).where(image_registries.c.id == registry_id)
            ).mappings().first()
            return self._registry(row) if row else None

    def save_registry(self, registry: ImageRegistry) -> ImageRegistry:
        registry.updated_at = utcnow()
        with self.session_factory.begin() as session:
            duplicate = session.execute(
                select(image_registries.c.id)
                .where(image_registries.c.registry_url == registry.registry_url)
                .where(image_registries.c.id != registry.id)
            ).first()
            if duplicate:
                raise ValueError("image registry already exists")
            existing = session.execute(
                select(image_registries).where(image_registries.c.id == registry.id)
            ).mappings().first()
            values = {
                "name": registry.name,
                "registry_type": registry.registry_type,
                "registry_url": registry.registry_url,
                "auth_config": registry.auth_config,
                "updated_at": registry.updated_at,
            }
            if existing:
                registry.created_at = existing["created_at"]
                session.execute(
                    image_registries.update()
                    .where(image_registries.c.id == registry.id)
                    .values(**values)
                )
            else:
                session.execute(
                    image_registries.insert().values(
                        id=registry.id,
                        created_at=registry.created_at,
                        **values,
                    )
                )
        return registry

    def list_namespaces(self, registry_id: str) -> list[ImageNamespace]:
        with self.session_factory() as session:
            rows = session.execute(
                select(image_namespaces)
                .where(image_namespaces.c.registry_id == registry_id)
                .order_by(image_namespaces.c.created_at)
            ).mappings().all()
            return [self._namespace(row) for row in rows]

    def get_namespace(self, namespace_id: str) -> Optional[ImageNamespace]:
        with self.session_factory() as session:
            row = session.execute(
                select(image_namespaces).where(image_namespaces.c.id == namespace_id)
            ).mappings().first()
            return self._namespace(row) if row else None

    def save_namespace(self, namespace: ImageNamespace) -> ImageNamespace:
        namespace.updated_at = utcnow()
        with self.session_factory.begin() as session:
            if not session.execute(
                select(image_registries.c.id).where(
                    image_registries.c.id == namespace.registry_id
                )
            ).first():
                raise KeyError("image registry not found")
            duplicate = session.execute(
                select(image_namespaces.c.id)
                .where(image_namespaces.c.registry_id == namespace.registry_id)
                .where(image_namespaces.c.name == namespace.name)
                .where(image_namespaces.c.id != namespace.id)
            ).first()
            if duplicate:
                raise ValueError("image namespace already exists")
            existing = session.execute(
                select(image_namespaces).where(image_namespaces.c.id == namespace.id)
            ).mappings().first()
            values = {
                "registry_id": namespace.registry_id,
                "name": namespace.name,
                "credentials": {
                    "username": namespace.username,
                    "password": namespace.password,
                    "api_client_id": namespace.api_client_id,
                    "api_client_secret": namespace.api_client_secret,
                },
                "remark": namespace.remark,
                "is_healthy": namespace.is_healthy,
                "last_checked_at": namespace.last_checked_at,
                "updated_at": namespace.updated_at,
            }
            if existing:
                namespace.created_at = existing["created_at"]
                session.execute(
                    image_namespaces.update()
                    .where(image_namespaces.c.id == namespace.id)
                    .values(**values)
                )
            else:
                session.execute(
                    image_namespaces.insert().values(
                        id=namespace.id,
                        created_at=namespace.created_at,
                        **values,
                    )
                )
        return namespace

    def delete_namespace(self, namespace_id: str) -> bool:
        with self.session_factory.begin() as session:
            exists = session.execute(
                select(image_namespaces.c.id).where(image_namespaces.c.id == namespace_id)
            ).first()
            if not exists:
                return False
            session.execute(delete(image_namespaces).where(image_namespaces.c.id == namespace_id))
            return True

    def update_namespace_health(
        self,
        namespace_id: str,
        is_healthy: bool,
        checked_at: datetime,
    ) -> None:
        with self.session_factory.begin() as session:
            result = session.execute(
                image_namespaces.update()
                .where(image_namespaces.c.id == namespace_id)
                .values(
                    is_healthy=is_healthy,
                    last_checked_at=checked_at,
                    updated_at=checked_at,
                )
            )
            if not result.rowcount:
                raise KeyError("image namespace not found")

    def count_repositories(self, namespace_id: str) -> int:
        with self.session_factory() as session:
            return int(
                session.execute(
                    select(func.count())
                    .select_from(image_repositories)
                    .where(image_repositories.c.namespace_id == namespace_id)
                ).scalar_one()
            )

    def save_repository(
        self,
        namespace_id: str,
        name: str,
        repository_id: str | None = None,
        remark: str | None = None,
        is_healthy: bool = True,
        last_checked_at: datetime | None = None,
    ) -> ImageRepository:
        repository_name = str(name or "").strip()
        if not repository_name:
            raise ValueError("repository name is required")
        with self.session_factory.begin() as session:
            namespace = session.execute(
                select(image_namespaces).where(image_namespaces.c.id == namespace_id)
            ).mappings().first()
            if not namespace:
                raise KeyError("image namespace not found")
            registry = session.execute(
                select(image_registries).where(
                    image_registries.c.id == namespace["registry_id"]
                )
            ).mappings().first()
            resolved_id = repository_id or str(uuid.uuid4())
            duplicate = session.execute(
                select(image_repositories.c.id)
                .where(image_repositories.c.namespace_id == namespace_id)
                .where(image_repositories.c.name == repository_name)
                .where(image_repositories.c.id != resolved_id)
            ).first()
            if duplicate:
                raise ValueError("image repository already exists")
            existing = session.execute(
                select(image_repositories).where(image_repositories.c.id == resolved_id)
            ).mappings().first()
            now = utcnow()
            checked_at = last_checked_at or now
            resolved_remark = (
                str(remark or "")
                if remark is not None
                else (existing["remark"] if existing else "")
            )
            image_repository = ImageRepository(
                id=resolved_id,
                registry_id=namespace["registry_id"],
                namespace_id=namespace_id,
                namespace=namespace["name"],
                name=repository_name,
                registry_url=registry["registry_url"],
                remark=resolved_remark,
                is_healthy=is_healthy,
                last_checked_at=checked_at,
                last_synced_at=existing["last_synced_at"] if existing else None,
                created_at=existing["created_at"] if existing else now,
                updated_at=now,
            )
            values = {
                "namespace_id": namespace_id,
                "name": repository_name,
                "remark": resolved_remark,
                "is_healthy": is_healthy,
                "last_checked_at": checked_at,
                "updated_at": now,
            }
            if existing:
                session.execute(
                    image_repositories.update()
                    .where(image_repositories.c.id == resolved_id)
                    .values(**values)
                )
            else:
                session.execute(
                    image_repositories.insert().values(
                        id=resolved_id,
                        last_synced_at=None,
                        created_at=now,
                        **values,
                    )
                )
            return image_repository

    def list_repositories(self, registry_id: str | None = None) -> list[ImageRepository]:
        stmt = self._repository_select().order_by(image_repositories.c.created_at)
        if registry_id is not None:
            stmt = stmt.where(image_namespaces.c.registry_id == registry_id)
        with self.session_factory() as session:
            return [self._repository(row) for row in session.execute(stmt).mappings().all()]

    def get_repository(self, repository_id: str) -> Optional[ImageRepository]:
        with self.session_factory() as session:
            row = session.execute(
                self._repository_select().where(image_repositories.c.id == repository_id)
            ).mappings().first()
            return self._repository(row) if row else None

    def find_repository(self, registry_url: str, namespace: str, name: str) -> Optional[ImageRepository]:
        with self.session_factory() as session:
            row = session.execute(
                self._repository_select()
                .where(image_registries.c.registry_url == registry_url)
                .where(image_namespaces.c.name == namespace)
                .where(image_repositories.c.name == name)
            ).mappings().first()
            return self._repository(row) if row else None

    def list_associated_services(self, repository_id: str) -> list[AssociatedService]:
        with self.session_factory() as session:
            rows = session.execute(
                select(
                    services.c.id,
                    services.c.project_id,
                    projects.c.name.label("project_name"),
                    services.c.name,
                )
                .select_from(services.join(projects, services.c.project_id == projects.c.id))
                .where(services.c.image_repository_id == repository_id)
                .order_by(projects.c.name, services.c.name)
            ).mappings().all()
            return [AssociatedService(**dict(row)) for row in rows]

    def update_repository_health(
        self,
        repository_id: str,
        is_healthy: bool,
        checked_at: datetime,
    ) -> None:
        with self.session_factory.begin() as session:
            result = session.execute(
                image_repositories.update()
                .where(image_repositories.c.id == repository_id)
                .values(
                    is_healthy=is_healthy,
                    last_checked_at=checked_at,
                    updated_at=checked_at,
                )
            )
            if not result.rowcount:
                raise KeyError("image repository not found")

    def delete_repository(self, repository_id: str) -> bool:
        with self.session_factory.begin() as session:
            exists = session.execute(
                select(image_repositories.c.id).where(image_repositories.c.id == repository_id)
            ).first()
            if not exists:
                return False
            session.execute(delete(image_repositories).where(image_repositories.c.id == repository_id))
            return True

    def replace_tags(self, repository_id: str, tags: list[ImageTagMetadata]) -> list[ImageTag]:
        synced_at = utcnow()
        rows = [
            ImageTag(
                id=str(uuid.uuid4()),
                repository_id=repository_id,
                tag=item.tag,
                platforms=list(item.platforms),
                synced_at=synced_at + timedelta(microseconds=index),
            )
            for index, item in enumerate(tags)
        ]
        with self.session_factory.begin() as session:
            if not session.execute(
                select(image_repositories.c.id).where(image_repositories.c.id == repository_id)
            ).first():
                raise KeyError("image repository not found")
            session.execute(delete(image_tags).where(image_tags.c.repository_id == repository_id))
            session.execute(
                image_repositories.update()
                .where(image_repositories.c.id == repository_id)
                .values(last_synced_at=synced_at, updated_at=synced_at)
            )
            for item in rows:
                session.execute(
                    image_tags.insert().values(
                        id=item.id,
                        repository_id=item.repository_id,
                        tag=item.tag,
                        platforms=[self._platform_value(platform) for platform in item.platforms],
                        synced_at=item.synced_at,
                    )
                )
        return rows

    def list_tags(self, repository_id: str) -> list[ImageTag]:
        with self.session_factory() as session:
            rows = session.execute(
                select(image_tags)
                .where(image_tags.c.repository_id == repository_id)
                .order_by(image_tags.c.synced_at)
            ).mappings().all()
            return [self._tag(row) for row in rows]

    @staticmethod
    def _repository_select():
        return (
            select(
                image_repositories.c.id,
                image_namespaces.c.registry_id,
                image_repositories.c.namespace_id,
                image_namespaces.c.name.label("namespace"),
                image_repositories.c.name,
                image_repositories.c.remark,
                image_registries.c.registry_url,
                image_repositories.c.is_healthy,
                image_repositories.c.last_checked_at,
                image_repositories.c.last_synced_at,
                image_repositories.c.created_at,
                image_repositories.c.updated_at,
            )
            .select_from(
                image_repositories
                .join(image_namespaces, image_repositories.c.namespace_id == image_namespaces.c.id)
                .join(image_registries, image_namespaces.c.registry_id == image_registries.c.id)
            )
        )

    @staticmethod
    def _registry(row) -> ImageRegistry:
        return ImageRegistry(
            id=row["id"],
            name=row["name"],
            registry_type=row["registry_type"],
            registry_url=row["registry_url"],
            auth_config=dict[str, str](row["auth_config"] or {}),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _namespace(row) -> ImageNamespace:
        credentials = dict(row.get("credentials") or {})
        return ImageNamespace(
            id=row["id"],
            registry_id=row["registry_id"],
            name=row["name"],
            username=str(credentials.get("username") or ""),
            password=str(credentials.get("password") or ""),
            api_client_id=str(credentials.get("api_client_id") or ""),
            api_client_secret=str(credentials.get("api_client_secret") or ""),
            remark=row["remark"] or "",
            is_healthy=bool(row["is_healthy"]),
            last_checked_at=PostgresImageRegistryRepository._aware_datetime(
                row["last_checked_at"]
            ),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _repository(row) -> ImageRepository:
        return ImageRepository(
            id=row["id"],
            registry_id=row["registry_id"],
            namespace_id=row["namespace_id"],
            namespace=row["namespace"],
            name=row["name"],
            registry_url=row["registry_url"],
            remark=row["remark"] or "",
            is_healthy=bool(row["is_healthy"]),
            last_checked_at=PostgresImageRegistryRepository._aware_datetime(
                row["last_checked_at"]
            ),
            last_synced_at=row["last_synced_at"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def _tag(self, row) -> ImageTag:
        return ImageTag(
            id=row["id"],
            repository_id=row["repository_id"],
            tag=row["tag"],
            platforms=[self._platform(item) for item in (row["platforms"] or [])],
            synced_at=row["synced_at"],
        )

    @staticmethod
    def _platform_value(item: ImagePlatformMetadata) -> dict[str, object]:
        return {
            "digest": item.digest,
            "platform": item.platform,
            "size_bytes": item.size_bytes,
            "created_at": item.created_at.isoformat() if item.created_at else None,
            "updated_at": item.updated_at.isoformat() if item.updated_at else None,
        }

    @staticmethod
    def _platform(item: dict[str, object]) -> ImagePlatformMetadata:
        created_at = item.get("created_at")
        updated_at = item.get("updated_at")
        return ImagePlatformMetadata(
            digest=str(item.get("digest") or ""),
            platform=str(item.get("platform") or "-"),
            size_bytes=int(item.get("size_bytes") or 0),
            created_at=datetime.fromisoformat(str(created_at)) if created_at else None,
            updated_at=datetime.fromisoformat(str(updated_at)) if updated_at else None,
        )

    @staticmethod
    def _aware_datetime(value: datetime) -> datetime:
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
