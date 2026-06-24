from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Optional, Protocol

from sqlalchemy import delete, select

from ..db.schema import (
    image_namespaces,
    image_registries,
    image_repositories,
    image_tags,
)
from .domain import (
    ImageNamespace,
    ImagePlatformMetadata,
    ImageRegistry,
    ImageRepository,
    ImageTag,
    ImageTagMetadata,
    utcnow,
)


class ImageRegistryRepository(Protocol):
    def list_registries(self) -> list[ImageRegistry]:
        ...

    def get_registry(self, registry_id: str) -> Optional[ImageRegistry]:
        ...

    def save_registry(self, registry: ImageRegistry) -> ImageRegistry:
        ...

    def delete_registry(self, registry_id: str) -> bool:
        ...

    def list_namespaces(self, registry_id: str) -> list[ImageNamespace]:
        ...

    def save_repository(
        self,
        registry_id: str,
        namespace: str,
        name: str,
        repository_id: str | None = None,
    ) -> ImageRepository:
        ...

    def list_repositories(self, registry_id: str | None = None) -> list[ImageRepository]:
        ...

    def get_repository(self, repository_id: str) -> Optional[ImageRepository]:
        ...

    def find_repository(self, registry_url: str, namespace: str, name: str) -> Optional[ImageRepository]:
        ...

    def delete_repository(self, repository_id: str) -> bool:
        ...

    def replace_tags(self, repository_id: str, tags: list[ImageTagMetadata]) -> list[ImageTag]:
        ...

    def list_tags(self, repository_id: str) -> list[ImageTag]:
        ...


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
        updated_at = utcnow()
        with self.session_factory.begin() as session:
            existing = session.execute(
                select(image_registries).where(image_registries.c.id == registry.id)
            ).mappings().first()
            registry.updated_at = updated_at
            if existing:
                registry.created_at = existing["created_at"]
                session.execute(
                    image_registries.update()
                    .where(image_registries.c.id == registry.id)
                    .values(
                        name=registry.name,
                        registry_type=registry.registry_type,
                        registry_url=registry.registry_url,
                        username=registry.username,
                        password=registry.password,
                        auth_config=registry.auth_config,
                        updated_at=registry.updated_at,
                    )
                )
            else:
                session.execute(
                    image_registries.insert().values(
                        id=registry.id,
                        name=registry.name,
                        registry_type=registry.registry_type,
                        registry_url=registry.registry_url,
                        username=registry.username,
                        password=registry.password,
                        auth_config=registry.auth_config,
                        created_at=registry.created_at,
                        updated_at=registry.updated_at,
                    )
                )
        return registry

    def delete_registry(self, registry_id: str) -> bool:
        with self.session_factory.begin() as session:
            exists = session.execute(
                select(image_registries.c.id).where(image_registries.c.id == registry_id)
            ).first()
            if not exists:
                return False
            session.execute(delete(image_registries).where(image_registries.c.id == registry_id))
            return True

    def list_namespaces(self, registry_id: str) -> list[ImageNamespace]:
        with self.session_factory() as session:
            rows = session.execute(
                select(image_namespaces)
                .where(image_namespaces.c.registry_id == registry_id)
                .order_by(image_namespaces.c.created_at)
            ).mappings().all()
            return [self._namespace(row) for row in rows]

    def save_repository(
        self,
        registry_id: str,
        namespace: str,
        name: str,
        repository_id: str | None = None,
    ) -> ImageRepository:
        with self.session_factory.begin() as session:
            registry = session.execute(
                select(image_registries).where(image_registries.c.id == registry_id)
            ).mappings().first()
            if not registry:
                raise KeyError("image registry not found")

            namespace_name = str(namespace or "").strip()
            repository_name = str(name or "").strip()
            if not namespace_name:
                raise ValueError("namespace is required")
            if not repository_name:
                raise ValueError("repository name is required")

            namespace_row = session.execute(
                select(image_namespaces)
                .where(image_namespaces.c.registry_id == registry_id)
                .where(image_namespaces.c.name == namespace_name)
            ).mappings().first()
            now = utcnow()
            if namespace_row:
                namespace_id = namespace_row["id"]
            else:
                namespace_id = str(uuid.uuid4())
                session.execute(
                    image_namespaces.insert().values(
                        id=namespace_id,
                        registry_id=registry_id,
                        name=namespace_name,
                        created_at=now,
                        updated_at=now,
                    )
                )

            resolved_repository_id = repository_id or str(uuid.uuid4())
            existing_repository = session.execute(
                select(image_repositories).where(image_repositories.c.id == resolved_repository_id)
            ).mappings().first()
            created_at = existing_repository["created_at"] if existing_repository else now
            last_synced_at = existing_repository["last_synced_at"] if existing_repository else None
            image_repository = ImageRepository(
                id=resolved_repository_id,
                registry_id=registry_id,
                namespace_id=namespace_id,
                namespace=namespace_name,
                name=repository_name,
                registry_url=registry["registry_url"],
                last_synced_at=last_synced_at,
                created_at=created_at,
                updated_at=now,
            )
            if existing_repository:
                session.execute(
                    image_repositories.update()
                    .where(image_repositories.c.id == image_repository.id)
                    .values(
                        registry_id=image_repository.registry_id,
                        namespace_id=image_repository.namespace_id,
                        name=image_repository.name,
                        updated_at=image_repository.updated_at,
                    )
                )
            else:
                session.execute(
                    image_repositories.insert().values(
                        id=image_repository.id,
                        registry_id=image_repository.registry_id,
                        namespace_id=image_repository.namespace_id,
                        name=image_repository.name,
                        last_synced_at=image_repository.last_synced_at,
                        created_at=image_repository.created_at,
                        updated_at=image_repository.updated_at,
                    )
                )
            return image_repository

    def list_repositories(self, registry_id: str | None = None) -> list[ImageRepository]:
        stmt = self._repository_select().order_by(image_repositories.c.created_at)
        if registry_id is not None:
            stmt = stmt.where(image_repositories.c.registry_id == registry_id)
        with self.session_factory() as session:
            rows = session.execute(stmt).mappings().all()
            return [self._repository(row) for row in rows]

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
        image_tag_rows = [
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
            exists = session.execute(
                select(image_repositories.c.id).where(image_repositories.c.id == repository_id)
            ).first()
            if not exists:
                raise KeyError("image repository not found")
            session.execute(delete(image_tags).where(image_tags.c.repository_id == repository_id))
            session.execute(
                image_repositories.update()
                .where(image_repositories.c.id == repository_id)
                .values(last_synced_at=synced_at, updated_at=synced_at)
            )
            for image_tag in image_tag_rows:
                session.execute(
                    image_tags.insert().values(
                        id=image_tag.id,
                        repository_id=image_tag.repository_id,
                        tag=image_tag.tag,
                        platforms=[
                            self._platform_value(item)
                            for item in image_tag.platforms
                        ],
                        synced_at=image_tag.synced_at,
                    )
                )
        return image_tag_rows

    def list_tags(self, repository_id: str) -> list[ImageTag]:
        with self.session_factory() as session:
            rows = session.execute(
                select(image_tags)
                .where(image_tags.c.repository_id == repository_id)
                .order_by(image_tags.c.synced_at)
            ).mappings().all()
            return [self._tag(row) for row in rows]

    def _repository_select(self):
        return (
            select(
                image_repositories.c.id,
                image_repositories.c.registry_id,
                image_repositories.c.namespace_id,
                image_namespaces.c.name.label("namespace"),
                image_repositories.c.name,
                image_registries.c.registry_url,
                image_repositories.c.last_synced_at,
                image_repositories.c.created_at,
                image_repositories.c.updated_at,
            )
            .select_from(
                image_repositories
                .join(image_registries, image_repositories.c.registry_id == image_registries.c.id)
                .join(image_namespaces, image_repositories.c.namespace_id == image_namespaces.c.id)
            )
        )

    def _registry(self, row) -> ImageRegistry:
        return ImageRegistry(
            id=row["id"],
            name=row["name"],
            registry_type=row["registry_type"],
            registry_url=row["registry_url"],
            username=row["username"] or "",
            password=row["password"] or "",
            auth_config=dict(row["auth_config"] or {}),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def _namespace(self, row) -> ImageNamespace:
        return ImageNamespace(
            id=row["id"],
            registry_id=row["registry_id"],
            name=row["name"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def _repository(self, row) -> ImageRepository:
        return ImageRepository(
            id=row["id"],
            registry_id=row["registry_id"],
            namespace_id=row["namespace_id"],
            namespace=row["namespace"],
            name=row["name"],
            registry_url=row["registry_url"],
            last_synced_at=row["last_synced_at"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def _tag(self, row) -> ImageTag:
        return ImageTag(
            id=row["id"],
            repository_id=row["repository_id"],
            tag=row["tag"],
            platforms=[
                self._platform(item)
                for item in (row["platforms"] or [])
            ],
            synced_at=row["synced_at"],
        )

    @staticmethod
    def _platform_value(item: ImagePlatformMetadata) -> dict[str, object]:
        return {
            "digest": item.digest,
            "platform": item.platform,
            "size_bytes": item.size_bytes,
            "created_at": item.created_at.isoformat() if item.created_at else None,
        }

    @staticmethod
    def _platform(item: dict[str, object]) -> ImagePlatformMetadata:
        created_at = item.get("created_at")
        return ImagePlatformMetadata(
            digest=str(item.get("digest") or ""),
            platform=str(item.get("platform") or "-"),
            size_bytes=int(item.get("size_bytes") or 0),
            created_at=datetime.fromisoformat(str(created_at)) if created_at else None,
        )
