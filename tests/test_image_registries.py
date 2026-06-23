import unittest

from app.image_registries.domain import (
    ImageRegistry,
    ImageRepository,
    parse_image_reference,
)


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
