import unittest
from datetime import datetime

from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.db.schema import metadata
from app.image_registries.domain import (
    ImageRegistry,
    ImageRepository,
    ImageTagMetadata,
    parse_image_reference,
)
from app.image_registries.repositories import PostgresImageRegistryRepository
from app.image_registries.services import ImageRegistryService


class ImageRegistryDomainTests(unittest.TestCase):
    def test_parse_image_reference_strips_tag_and_digest(self) -> None:
        parsed = parse_image_reference(
            "crpi-cayqrvwyllekrteg.cn-beijing.personal.cr.aliyuncs.com/"
            "personal_demos/test-case-generate:20260623@sha256:abc"
        )

        self.assertEqual(parsed.registry_url, "crpi-cayqrvwyllekrteg.cn-beijing.personal.cr.aliyuncs.com")
        self.assertEqual(parsed.namespace, "personal_demos")
        self.assertEqual(parsed.repository, "test-case-generate")
        self.assertEqual(
            parsed.full_name,
            "crpi-cayqrvwyllekrteg.cn-beijing.personal.cr.aliyuncs.com/personal_demos/test-case-generate",
        )

    def test_parse_image_reference_requires_three_levels(self) -> None:
        with self.assertRaisesRegex(ValueError, "image reference must include registry, namespace, and repository"):
            parse_image_reference("nginx:latest")

    def test_parse_image_reference_rejects_empty_path_components(self) -> None:
        invalid_references = [
            "/registry/ns/repo",
            "registry/ns/repo/",
            "registry/ns//repo",
        ]

        for image_reference in invalid_references:
            with self.subTest(image_reference=image_reference):
                with self.assertRaisesRegex(
                    ValueError,
                    "image reference must include registry, namespace, and repository",
                ):
                    parse_image_reference(image_reference)

    def test_image_repository_full_name_uses_registry_namespace_and_name(self) -> None:
        registry = ImageRegistry(
            id="registry-1",
            name="Aliyun Personal",
            registry_type="aliyun_acr",
            registry_url="crpi.example.com",
            username="user",
            password="secret",
        )
        repository = ImageRepository(
            id="repo-1",
            registry_id=registry.id,
            namespace_id="namespace-1",
            namespace="personal_demos",
            name="test-case-generate",
            registry_url=registry.registry_url,
        )

        self.assertEqual(repository.full_name, "crpi.example.com/personal_demos/test-case-generate")


class ImageRegistryRepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:", future=True)

        @event.listens_for(self.engine, "connect")
        def enable_foreign_keys(dbapi_connection, connection_record) -> None:
            dbapi_connection.execute("PRAGMA foreign_keys=ON")

        metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine, future=True)
        self.repository = PostgresImageRegistryRepository(self.session_factory)

    def test_saves_repository_and_reuses_namespace(self) -> None:
        registry = self.repository.save_registry(
            ImageRegistry(
                id="registry-1",
                name="Aliyun",
                registry_type="aliyun_acr",
                registry_url="crpi.example.com",
                username="user",
                password="secret",
            )
        )

        first = self.repository.save_repository(registry.id, "personal_demos", "api")
        second = self.repository.save_repository(registry.id, "personal_demos", "worker")
        namespaces = self.repository.list_namespaces(registry.id)

        self.assertEqual(first.full_name, "crpi.example.com/personal_demos/api")
        self.assertEqual(second.namespace_id, first.namespace_id)
        self.assertEqual([item.name for item in namespaces], ["personal_demos"])

    def test_replaces_synced_tags_for_repository(self) -> None:
        registry = self.repository.save_registry(
            ImageRegistry(
                id="registry-1",
                name="Aliyun",
                registry_type="aliyun_acr",
                registry_url="crpi.example.com",
            )
        )
        image_repository = self.repository.save_repository(registry.id, "personal_demos", "api")

        self.repository.replace_tags(
            image_repository.id,
            [
                ImageTagMetadata(tag="latest", digest="sha256:a", size_bytes=1048576, platform="linux/amd64"),
                ImageTagMetadata(tag="stable", digest="sha256:b", size_bytes=2097152, platform="linux/arm64"),
            ],
        )

        tags = self.repository.list_tags(image_repository.id)
        refreshed = self.repository.get_repository(image_repository.id)
        self.assertEqual([tag.tag for tag in tags], ["latest", "stable"])
        self.assertEqual(tags[0].size_bytes, 1048576)
        self.assertIsNotNone(refreshed.last_synced_at)

    def test_updating_registry_preserves_repository_and_tags(self) -> None:
        original_created_at = datetime(2026, 1, 1)
        registry = self.repository.save_registry(
            ImageRegistry(
                id="registry-1",
                name="Aliyun",
                registry_type="aliyun_acr",
                registry_url="crpi.example.com",
                created_at=original_created_at,
            )
        )
        image_repository = self.repository.save_repository(registry.id, "personal_demos", "api")
        self.repository.replace_tags(
            image_repository.id,
            [ImageTagMetadata(tag="latest", digest="sha256:a", size_bytes=1048576)],
        )

        self.repository.save_registry(
            ImageRegistry(
                id=registry.id,
                name="Aliyun Updated",
                registry_type="aliyun_acr",
                registry_url="crpi-updated.example.com",
                created_at=datetime(2026, 2, 1),
            )
        )

        refreshed_registry = self.repository.get_registry(registry.id)
        refreshed_repository = self.repository.get_repository(image_repository.id)
        tags = self.repository.list_tags(image_repository.id)
        self.assertEqual(refreshed_registry.created_at, original_created_at)
        self.assertEqual(refreshed_registry.name, "Aliyun Updated")
        self.assertEqual(refreshed_repository.full_name, "crpi-updated.example.com/personal_demos/api")
        self.assertEqual([tag.tag for tag in tags], ["latest"])

    def test_resaving_existing_repository_preserves_tags_and_last_synced_at(self) -> None:
        registry = self.repository.save_registry(
            ImageRegistry(
                id="registry-1",
                name="Aliyun",
                registry_type="aliyun_acr",
                registry_url="crpi.example.com",
            )
        )
        image_repository = self.repository.save_repository(registry.id, "personal_demos", "api")
        self.repository.replace_tags(
            image_repository.id,
            [ImageTagMetadata(tag="latest", digest="sha256:a", size_bytes=1048576)],
        )
        synced_repository = self.repository.get_repository(image_repository.id)
        original_created_at = synced_repository.created_at

        self.repository.save_repository(
            registry.id,
            "personal_demos",
            "api-renamed",
            repository_id=image_repository.id,
        )

        refreshed_repository = self.repository.get_repository(image_repository.id)
        tags = self.repository.list_tags(image_repository.id)
        self.assertEqual(refreshed_repository.name, "api-renamed")
        self.assertEqual(refreshed_repository.created_at, original_created_at)
        self.assertEqual(refreshed_repository.last_synced_at, synced_repository.last_synced_at)
        self.assertEqual([tag.tag for tag in tags], ["latest"])

    def test_replace_tags_requires_existing_repository(self) -> None:
        with self.assertRaisesRegex(KeyError, "image repository not found"):
            self.repository.replace_tags("missing", [])

    def test_replace_tags_rejects_duplicate_tag_metadata(self) -> None:
        registry = self.repository.save_registry(
            ImageRegistry(
                id="registry-1",
                name="Aliyun",
                registry_type="aliyun_acr",
                registry_url="crpi.example.com",
            )
        )
        image_repository = self.repository.save_repository(registry.id, "personal_demos", "api")

        with self.assertRaises(IntegrityError):
            self.repository.replace_tags(
                image_repository.id,
                [ImageTagMetadata(tag="latest"), ImageTagMetadata(tag="latest")],
            )


class FakeRegistryClient:
    def __init__(self, tags: list[ImageTagMetadata]) -> None:
        self.tags = tags

    def list_tag_metadata(self, registry: ImageRegistry, repository):
        return self.tags


class ImageRegistryServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:", future=True)
        metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine, future=True)
        self.repository = PostgresImageRegistryRepository(self.session_factory)
        self.service = ImageRegistryService(
            self.repository,
            client_factory=lambda registry: FakeRegistryClient(
                [ImageTagMetadata(tag="latest", digest="sha256:a", size_bytes=1024, platform="linux/amd64")]
            ),
        )

    def test_creates_registry_and_repository_then_resolves_image(self) -> None:
        registry = self.service.create_registry(
            name="Aliyun",
            registry_type="aliyun_acr",
            registry_url="crpi.example.com",
            username="user",
            password="secret",
        )
        image_repository = self.service.create_repository(registry.id, "personal_demos", "api")

        self.assertEqual(self.service.resolve_repository_full_name(image_repository.id), "crpi.example.com/personal_demos/api")
        self.assertEqual(self.service.find_repository_for_image("crpi.example.com/personal_demos/api:latest").id, image_repository.id)

    def test_sync_tags_uses_registry_client_and_persists_metadata(self) -> None:
        registry = self.service.create_registry("Aliyun", "aliyun_acr", "crpi.example.com")
        image_repository = self.service.create_repository(registry.id, "personal_demos", "api")

        tags = self.service.sync_tags(image_repository.id)

        self.assertEqual(len(tags), 1)
        self.assertEqual(tags[0].tag, "latest")
        self.assertEqual(self.service.list_tags(image_repository.id)[0].platform, "linux/amd64")

    def test_update_repository_changes_namespace_and_name_without_changing_id(self) -> None:
        registry = self.service.create_registry("Aliyun", "aliyun_acr", "crpi.example.com")
        image_repository = self.service.create_repository(registry.id, "personal_demos", "api")

        updated = self.service.update_repository(
            image_repository.id,
            registry.id,
            "personal_tools",
            "worker",
        )

        self.assertEqual(updated.id, image_repository.id)
        self.assertEqual(updated.namespace, "personal_tools")
        self.assertEqual(updated.name, "worker")
        self.assertEqual(updated.full_name, "crpi.example.com/personal_tools/worker")

    def test_update_repository_requires_existing_repository(self) -> None:
        registry = self.service.create_registry("Aliyun", "aliyun_acr", "crpi.example.com")

        with self.assertRaisesRegex(KeyError, "image repository not found"):
            self.service.update_repository("missing", registry.id, "personal_demos", "api")

    def test_registry_url_normalization_accepts_uppercase_scheme(self) -> None:
        registry = self.service.create_registry("Aliyun", "aliyun_acr", "HTTPS://crpi.example.com/")

        self.assertEqual(registry.registry_url, "crpi.example.com")

    def test_registry_url_normalization_rejects_path(self) -> None:
        with self.assertRaisesRegex(ValueError, "registry url must be a host without path"):
            self.service.create_registry("Aliyun", "aliyun_acr", "https://crpi.example.com/v2")

    def test_update_registry_preserves_password_when_empty_password_is_passed(self) -> None:
        registry = self.service.create_registry(
            "Aliyun",
            "aliyun_acr",
            "crpi.example.com",
            username="user",
            password="secret",
        )

        updated = self.service.update_registry(
            registry.id,
            "Aliyun Updated",
            "aliyun_acr",
            "crpi.example.com",
            username="updated-user",
            password="",
        )

        self.assertEqual(updated.password, "secret")
        self.assertEqual(self.service.get_registry(registry.id).password, "secret")
