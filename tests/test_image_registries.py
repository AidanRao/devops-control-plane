import unittest
import asyncio
import time
from base64 import b64encode
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse

from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.db.schema import metadata
from app.image_registries.clients import (
    ACCEPT_MANIFESTS,
    AliyunAcrRegistryClient,
    DockerManifestInspector,
    RegistryAuthenticationError,
    RegistryClientError,
    RegistryConnectionError,
    RegistryResponseError,
    create_registry_client,
)
from app.image_registries.domain import (
    ImagePlatformMetadata,
    ImageRegistry,
    ImageRepository,
    ImageTag,
    ImageTagMetadata,
    parse_image_reference,
)
from app.image_registries.repositories import PostgresImageRegistryRepository
from app.image_registries.services import ImageRegistryService
from unittest.mock import patch
from app.api import routes


class RegistryClientErrorTests(unittest.TestCase):
    def test_registry_client_failures_are_not_validation_errors(self) -> None:
        self.assertFalse(issubclass(RegistryClientError, ValueError))


class ImageRegistryApiTests(unittest.TestCase):
    def test_registry_and_repository_api_hide_password(self) -> None:
        engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
        metadata.create_all(engine)
        service = ImageRegistryService(
            PostgresImageRegistryRepository(sessionmaker(bind=engine, future=True)),
            client_factory=lambda registry: object(),
        )
        with patch.object(routes, "image_registry_service", service):
            registry = asyncio.run(
                routes.create_image_registry_endpoint(
                    routes.ImageRegistryPayload(
                        name="Aliyun API Test",
                        registry_type="aliyun_acr",
                        registry_url="api-test.registry.example.com",
                        username="user",
                        password="secret",
                        auth_config={},
                    )
                )
            )
            repository = asyncio.run(
                routes.create_image_repository_endpoint(
                    routes.ImageRepositoryPayload(
                        registry_id=registry.id,
                        namespace="personal_demos",
                        name="api",
                    )
                )
            )

        self.assertTrue(registry.has_password)
        self.assertNotIn("secret", str(registry))
        self.assertEqual(
            repository.full_name,
            "api-test.registry.example.com/personal_demos/api",
        )

    def test_image_tag_view_keeps_platform_specific_metadata(self) -> None:
        tag = ImageTag(
            id="tag-1",
            repository_id="repo-1",
            tag="v1.0.0",
            platforms=[
                ImagePlatformMetadata(
                    digest="sha256:amd",
                    platform="linux/amd64",
                    size_bytes=100,
                    created_at=datetime(2026, 6, 23, 10, 0, tzinfo=timezone.utc),
                ),
                ImagePlatformMetadata(
                    digest="sha256:arm",
                    platform="linux/arm64",
                    size_bytes=80,
                    created_at=datetime(2026, 6, 23, 10, 1, tzinfo=timezone.utc),
                ),
            ],
        )

        view = routes._image_tag_view(tag)

        self.assertEqual(len(view.platforms), 2)
        self.assertEqual(view.platforms[1].size_bytes, 80)


class DockerManifestInspectorTests(unittest.TestCase):
    def test_extracts_single_arch_size_created_and_platform(self) -> None:
        inspector = DockerManifestInspector(
            fetch_manifest=lambda ref: {
                "mediaType": "application/vnd.docker.distribution.manifest.v2+json",
                "config": {"digest": "sha256:config"},
                "layers": [{"size": 100}, {"size": 200}],
            },
            fetch_blob=lambda digest: {"created": "2026-06-23T10:00:00Z"},
        )

        metadata = inspector.inspect("latest")

        self.assertEqual(metadata.tag, "latest")
        self.assertEqual(len(metadata.platforms), 1)
        self.assertEqual(metadata.platforms[0].digest, "sha256:config")
        self.assertEqual(metadata.platforms[0].size_bytes, 300)
        self.assertEqual(
            metadata.platforms[0].created_at,
            datetime(2026, 6, 23, 10, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(metadata.platforms[0].platform, "-")

    def test_extracts_every_valid_platform_with_variant(self) -> None:
        manifests = {
            "v1.0.0": {
                "mediaType": "application/vnd.docker.distribution.manifest.list.v2+json",
                "manifests": [
                    {"digest": "sha256:amd", "platform": {"os": "linux", "architecture": "amd64"}},
                    {"digest": "sha256:arm", "platform": {"os": "linux", "architecture": "arm64"}},
                    {
                        "digest": "sha256:armv7",
                        "platform": {
                            "os": "linux",
                            "architecture": "arm",
                            "variant": "v7",
                        },
                    },
                    {"digest": "sha256:unknown", "platform": {"os": "unknown", "architecture": "unknown"}},
                ],
            },
            "sha256:amd": {
                "mediaType": "application/vnd.docker.distribution.manifest.v2+json",
                "config": {"digest": "sha256:config-amd"},
                "layers": [{"size": 100}],
            },
            "sha256:arm": {
                "mediaType": "application/vnd.docker.distribution.manifest.v2+json",
                "config": {"digest": "sha256:config-arm"},
                "layers": [{"size": 80}],
            },
            "sha256:armv7": {
                "mediaType": "application/vnd.docker.distribution.manifest.v2+json",
                "config": {"digest": "sha256:config-armv7"},
                "layers": [{"size": 70}],
            },
        }
        configs = {
            "sha256:config-amd": {"created": "2026-06-23T10:00:00Z"},
            "sha256:config-arm": {"created": "2026-06-23T10:01:00Z"},
            "sha256:config-armv7": {"created": "2026-06-23T10:02:00Z"},
        }
        inspector = DockerManifestInspector(
            fetch_manifest=lambda ref: manifests[ref],
            fetch_blob=lambda digest: configs[digest],
        )

        metadata = inspector.inspect("v1.0.0")

        self.assertEqual(
            [(item.platform, item.size_bytes) for item in metadata.platforms],
            [
                ("linux/amd64", 100),
                ("linux/arm64", 80),
                ("linux/arm/v7", 70),
            ],
        )

    def test_rejects_manifest_index_without_valid_platform(self) -> None:
        inspector = DockerManifestInspector(
            fetch_manifest=lambda ref: {
                "mediaType": "application/vnd.oci.image.index.v1+json",
                "manifests": [
                    {"digest": "sha256:unknown", "platform": {"os": "unknown", "architecture": "unknown"}},
                ],
            },
            fetch_blob=lambda digest: {},
        )

        with self.assertRaisesRegex(RegistryResponseError, "manifest index has no valid platform"):
            inspector.inspect("latest")

    def test_rejects_invalid_image_creation_time_with_tag_context(self) -> None:
        inspector = DockerManifestInspector(
            fetch_manifest=lambda ref: {
                "mediaType": "application/vnd.oci.image.manifest.v1+json",
                "config": {"digest": "sha256:config"},
                "layers": [],
            },
            fetch_blob=lambda digest: {"created": "not-a-time"},
        )

        with self.assertRaisesRegex(RegistryResponseError, "invalid created time for image tag latest"):
            inspector.inspect("latest")

    def test_treats_created_time_without_timezone_as_utc(self) -> None:
        inspector = DockerManifestInspector(
            fetch_manifest=lambda ref: {
                "mediaType": "application/vnd.oci.image.manifest.v1+json",
                "config": {"digest": "sha256:config"},
                "layers": [],
            },
            fetch_blob=lambda digest: {"created": "2026-06-23T10:00:00"},
        )

        metadata = inspector.inspect("latest")

        self.assertEqual(
            metadata.platforms[0].created_at,
            datetime(2026, 6, 23, 10, 0, tzinfo=timezone.utc),
        )


class FakeHttpResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        return None

    def read(self) -> bytes:
        return self._body


class AliyunAcrRegistryClientTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = ImageRegistry(
            id="registry-1",
            name="Aliyun",
            registry_type="aliyun_acr",
            registry_url="crpi-example.cn-beijing.personal.cr.aliyuncs.com",
            username="acr-user",
            password="acr-password",
        )
        self.repository = ImageRepository(
            id="repository-1",
            registry_id=self.registry.id,
            namespace_id="namespace-1",
            namespace="personal_demos",
            name="api",
            registry_url=self.registry.registry_url,
        )

    def test_fetches_token_tags_manifest_and_blob_metadata(self) -> None:
        requests = []

        def fake_urlopen(request, timeout):
            requests.append((request, timeout))
            path = urlparse(request.full_url).path
            if path == "/auth":
                return FakeHttpResponse(b'{"token":"registry-token"}')
            if path.endswith("/tags/list"):
                return FakeHttpResponse(b'{"tags":["latest"]}')
            if path.endswith("/manifests/latest"):
                return FakeHttpResponse(
                    b'{"mediaType":"application/vnd.docker.distribution.manifest.v2+json",'
                    b'"config":{"digest":"sha256:config"},"layers":[{"size":128},{"size":256}]}'
                )
            if path.endswith("/blobs/sha256:config"):
                return FakeHttpResponse(b'{"created":"2026-06-23T10:00:00Z"}')
            raise AssertionError(f"unexpected request: {request.full_url}")

        tags = AliyunAcrRegistryClient(urlopen_func=fake_urlopen).list_tag_metadata(
            self.registry,
            self.repository,
        )

        self.assertEqual(len(tags), 1)
        self.assertEqual(tags[0].tag, "latest")
        self.assertEqual(tags[0].platforms[0].size_bytes, 384)
        self.assertEqual(
            tags[0].platforms[0].created_at,
            datetime(2026, 6, 23, 10, 0, tzinfo=timezone.utc),
        )

        token_request = requests[0][0]
        token_query = parse_qs(urlparse(token_request.full_url).query)
        self.assertEqual(token_query["service"], ["registry.aliyuncs.com:cn-beijing:26842"])
        self.assertEqual(token_query["scope"], ["repository:personal_demos/api:pull"])
        expected_basic = b64encode(b"acr-user:acr-password").decode("ascii")
        self.assertEqual(token_request.get_header("Authorization"), f"Basic {expected_basic}")

        manifest_request = requests[2][0]
        self.assertEqual(manifest_request.get_header("Authorization"), "Bearer registry-token")
        self.assertEqual(manifest_request.get_header("Accept"), ACCEPT_MANIFESTS)
        self.assertTrue(all(timeout == 30 for _, timeout in requests))

    def test_auth_config_overrides_realm_and_service(self) -> None:
        requests = []
        self.registry.auth_config = {
            "realm": "https://auth.example.com/custom-token",
            "service": "custom-registry-service",
        }

        def fake_urlopen(request, timeout):
            requests.append(request)
            if urlparse(request.full_url).path == "/custom-token":
                return FakeHttpResponse(b'{"access_token":"registry-token"}')
            return FakeHttpResponse(b'{"tags":[]}')

        tags = AliyunAcrRegistryClient(urlopen_func=fake_urlopen).list_tag_metadata(
            self.registry,
            self.repository,
        )

        self.assertEqual(tags, [])
        token_url = urlparse(requests[0].full_url)
        self.assertEqual(f"{token_url.scheme}://{token_url.netloc}{token_url.path}", "https://auth.example.com/custom-token")
        self.assertEqual(parse_qs(token_url.query)["service"], ["custom-registry-service"])

    def test_concurrent_tag_inspection_preserves_registry_order(self) -> None:
        completed = []

        class FakeInspector:
            def inspect(self, tag: str) -> ImageTagMetadata:
                if tag == "first":
                    time.sleep(0.03)
                completed.append(tag)
                return ImageTagMetadata(
                    tag=tag,
                    platforms=[ImagePlatformMetadata(platform="linux/amd64")],
                )

        client = AliyunAcrRegistryClient(max_workers=2)
        result = client._inspect_tags(["first", "second"], FakeInspector())

        self.assertEqual(completed, ["second", "first"])
        self.assertEqual([item.tag for item in result], ["first", "second"])

    def test_merges_token_parameters_into_existing_realm_query(self) -> None:
        requests = []
        self.registry.auth_config = {
            "realm": (
                "https://auth.example.com/token?audience=acr"
                "&service=legacy-service&scope=legacy-scope#ignored"
            ),
            "service": "current-service",
        }

        def fake_urlopen(request, timeout):
            requests.append(request)
            if len(requests) == 1:
                return FakeHttpResponse(b'{"token":"registry-token"}')
            return FakeHttpResponse(b'{"tags":[]}')

        AliyunAcrRegistryClient(urlopen_func=fake_urlopen).list_tag_metadata(
            self.registry,
            self.repository,
        )

        token_url = urlparse(requests[0].full_url)
        token_query = parse_qs(token_url.query)
        self.assertEqual(token_query["audience"], ["acr"])
        self.assertEqual(token_query["service"], ["current-service"])
        self.assertEqual(token_query["scope"], ["repository:personal_demos/api:pull"])
        self.assertEqual(token_url.fragment, "")

    def test_encodes_registry_api_path_segments_without_changing_url_semantics(self) -> None:
        requests = []
        responses = [
            b'{"token":"registry-token"}',
            b'{"tags":["release/one?#"]}',
            (
                b'{"mediaType":"application/vnd.oci.image.manifest.v1+json",'
                b'"config":{"digest":"sha256:abc/def?#"},"layers":[]}'
            ),
            b'{"created":"2026-06-23T10:00:00Z"}',
        ]
        self.repository.namespace = "team/blue?x#y"
        self.repository.name = "api/worker?x#y"

        def fake_urlopen(request, timeout):
            requests.append(request)
            return FakeHttpResponse(responses[len(requests) - 1])

        AliyunAcrRegistryClient(urlopen_func=fake_urlopen).list_tag_metadata(
            self.registry,
            self.repository,
        )

        self.assertEqual(
            urlparse(requests[1].full_url).path,
            "/v2/team%2Fblue%3Fx%23y/api%2Fworker%3Fx%23y/tags/list",
        )
        self.assertEqual(
            urlparse(requests[2].full_url).path,
            "/v2/team%2Fblue%3Fx%23y/api%2Fworker%3Fx%23y/manifests/release%2Fone%3F%23",
        )
        self.assertEqual(
            urlparse(requests[3].full_url).path,
            "/v2/team%2Fblue%3Fx%23y/api%2Fworker%3Fx%23y/blobs/sha256:abc%2Fdef%3F%23",
        )

    def test_preserves_digest_colon_when_fetching_child_manifest(self) -> None:
        requests = []
        responses = [
            b'{"token":"registry-token"}',
            b'{"tags":["latest"]}',
            (
                b'{"mediaType":"application/vnd.oci.image.index.v1+json","manifests":['
                b'{"digest":"sha256:child/unsafe?#","platform":{"os":"linux","architecture":"amd64"}}]}'
            ),
            (
                b'{"mediaType":"application/vnd.oci.image.manifest.v1+json",'
                b'"config":{"digest":"sha256:config"},"layers":[]}'
            ),
            b'{"created":"2026-06-23T10:00:00Z"}',
        ]

        def fake_urlopen(request, timeout):
            requests.append(request)
            return FakeHttpResponse(responses[len(requests) - 1])

        AliyunAcrRegistryClient(urlopen_func=fake_urlopen).list_tag_metadata(
            self.registry,
            self.repository,
        )

        self.assertEqual(
            urlparse(requests[3].full_url).path,
            "/v2/personal_demos/api/manifests/sha256:child%2Funsafe%3F%23",
        )

    def test_rejects_token_response_without_token(self) -> None:
        client = AliyunAcrRegistryClient(
            urlopen_func=lambda request, timeout: FakeHttpResponse(b"{}"),
        )

        with self.assertRaisesRegex(RegistryResponseError, "token response did not include a token"):
            client.list_tag_metadata(self.registry, self.repository)

    def test_rejects_non_list_tags_as_response_error(self) -> None:
        responses = [
            b'{"token":"registry-token"}',
            b'{"tags":"latest"}',
        ]
        request_count = 0

        def fake_urlopen(request, timeout):
            nonlocal request_count
            response = FakeHttpResponse(responses[request_count])
            request_count += 1
            return response

        client = AliyunAcrRegistryClient(urlopen_func=fake_urlopen)

        with self.assertRaisesRegex(RegistryResponseError, "must contain a list"):
            client.list_tag_metadata(self.registry, self.repository)

    def test_rejects_invalid_json_response(self) -> None:
        client = AliyunAcrRegistryClient(
            urlopen_func=lambda request, timeout: FakeHttpResponse(b"not-json"),
        )

        with self.assertRaisesRegex(RegistryResponseError, "invalid JSON response"):
            client.list_tag_metadata(self.registry, self.repository)

    def test_maps_unauthorized_http_responses_to_authentication_error(self) -> None:
        for status in (401, 403):
            with self.subTest(status=status):
                def reject(request, timeout):
                    raise HTTPError(request.full_url, status, "denied", {}, None)

                client = AliyunAcrRegistryClient(urlopen_func=reject)

                with self.assertRaisesRegex(RegistryAuthenticationError, f"HTTP {status}"):
                    client.list_tag_metadata(self.registry, self.repository)

    def test_maps_url_errors_to_connection_error(self) -> None:
        def reject(request, timeout):
            raise URLError("network unavailable")

        client = AliyunAcrRegistryClient(urlopen_func=reject)

        with self.assertRaisesRegex(RegistryConnectionError, "registry connection failed"):
            client.list_tag_metadata(self.registry, self.repository)

    def test_maps_timeouts_to_connection_error(self) -> None:
        def reject(request, timeout):
            raise TimeoutError("timed out")

        client = AliyunAcrRegistryClient(urlopen_func=reject)

        with self.assertRaisesRegex(RegistryConnectionError, "registry connection failed"):
            client.list_tag_metadata(self.registry, self.repository)

    def test_maps_other_http_errors_to_response_error(self) -> None:
        def reject(request, timeout):
            raise HTTPError(request.full_url, 500, "server error", {}, None)

        client = AliyunAcrRegistryClient(urlopen_func=reject)

        with self.assertRaisesRegex(RegistryResponseError, "HTTP 500"):
            client.list_tag_metadata(self.registry, self.repository)

    def test_error_messages_omit_query_and_fragment(self) -> None:
        self.registry.auth_config["realm"] = (
            "https://auth.example.com/token?existing=visible&secret=sensitive#private"
        )

        def reject(request, timeout):
            raise HTTPError(request.full_url, 500, "server error", {}, None)

        client = AliyunAcrRegistryClient(urlopen_func=reject)

        with self.assertRaises(RegistryResponseError) as context:
            client.list_tag_metadata(self.registry, self.repository)

        message = str(context.exception)
        self.assertIn("https://auth.example.com/token", message)
        self.assertNotIn("existing", message)
        self.assertNotIn("sensitive", message)
        self.assertNotIn("private", message)
        self.assertNotIn("service=", message)
        self.assertNotIn("scope=", message)

    def test_create_registry_client_supports_only_aliyun_acr(self) -> None:
        self.assertIsInstance(create_registry_client(self.registry), AliyunAcrRegistryClient)

        self.registry.registry_type = "unknown"
        with self.assertRaisesRegex(ValueError, "unsupported registry type: unknown"):
            create_registry_client(self.registry)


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

    def test_replaces_and_reloads_tag_platform_metadata(self) -> None:
        registry = self.repository.save_registry(
            ImageRegistry(
                id="registry-platforms",
                name="Aliyun",
                registry_type="aliyun_acr",
                registry_url="crpi.platforms.example.com",
            )
        )
        image_repository = self.repository.save_repository(
            registry.id,
            "personal_demos",
            "api",
        )
        platforms = [
            ImagePlatformMetadata(
                digest="sha256:amd",
                platform="linux/amd64",
                size_bytes=100,
                created_at=datetime(2026, 6, 23, 10, 0, tzinfo=timezone.utc),
            ),
            ImagePlatformMetadata(
                digest="sha256:armv7",
                platform="linux/arm/v7",
                size_bytes=80,
                created_at=datetime(2026, 6, 23, 10, 2, tzinfo=timezone.utc),
            ),
        ]

        self.repository.replace_tags(
            image_repository.id,
            [ImageTagMetadata(tag="v1.0.0", platforms=platforms)],
        )

        tag = self.repository.list_tags(image_repository.id)[0]
        self.assertEqual(tag.platforms, platforms)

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
                ImageTagMetadata(
                    tag="latest",
                    platforms=[
                        ImagePlatformMetadata(
                            digest="sha256:a",
                            size_bytes=1048576,
                            platform="linux/amd64",
                        )
                    ],
                ),
                ImageTagMetadata(
                    tag="stable",
                    platforms=[
                        ImagePlatformMetadata(
                            digest="sha256:b",
                            size_bytes=2097152,
                            platform="linux/arm64",
                        )
                    ],
                ),
            ],
        )

        tags = self.repository.list_tags(image_repository.id)
        refreshed = self.repository.get_repository(image_repository.id)
        self.assertEqual([tag.tag for tag in tags], ["latest", "stable"])
        self.assertEqual(tags[0].platforms[0].size_bytes, 1048576)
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
            [
                ImageTagMetadata(
                    tag="latest",
                    platforms=[
                        ImagePlatformMetadata(
                            digest="sha256:a",
                            size_bytes=1048576,
                        )
                    ],
                )
            ],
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
            [
                ImageTagMetadata(
                    tag="latest",
                    platforms=[
                        ImagePlatformMetadata(
                            digest="sha256:a",
                            size_bytes=1048576,
                        )
                    ],
                )
            ],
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


class FailingRegistryClient:
    def list_tag_metadata(self, registry: ImageRegistry, repository):
        raise RegistryResponseError("child failed")


class ImageRegistryServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:", future=True)
        metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine, future=True)
        self.repository = PostgresImageRegistryRepository(self.session_factory)
        self.service = ImageRegistryService(
            self.repository,
            client_factory=lambda registry: FakeRegistryClient(
                [
                    ImageTagMetadata(
                        tag="latest",
                        platforms=[
                            ImagePlatformMetadata(
                                digest="sha256:a",
                                size_bytes=1024,
                                platform="linux/amd64",
                            )
                        ],
                    )
                ]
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
        self.assertEqual(
            self.service.list_tags(image_repository.id)[0].platforms[0].platform,
            "linux/amd64",
        )

    def test_failed_sync_preserves_existing_tag_metadata(self) -> None:
        registry = self.service.create_registry(
            "Aliyun",
            "aliyun_acr",
            "crpi.example.com",
        )
        image_repository = self.service.create_repository(
            registry.id,
            "personal_demos",
            "api",
        )
        self.repository.replace_tags(
            image_repository.id,
            [
                ImageTagMetadata(
                    tag="stable",
                    platforms=[
                        ImagePlatformMetadata(
                            platform="linux/amd64",
                            size_bytes=10,
                        )
                    ],
                )
            ],
        )
        self.service.client_factory = lambda registry: FailingRegistryClient()

        with self.assertRaisesRegex(RegistryResponseError, "child failed"):
            self.service.sync_tags(image_repository.id)

        self.assertEqual(
            self.service.list_tags(image_repository.id)[0].platforms[0].size_bytes,
            10,
        )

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

    def test_registry_url_normalization_rejects_empty_query_or_fragment(self) -> None:
        for registry_url in ("https://query.example.com?", "https://fragment.example.com#"):
            with self.subTest(registry_url=registry_url):
                with self.assertRaisesRegex(ValueError, "registry url must be a host without path"):
                    self.service.create_registry("Aliyun", "aliyun_acr", registry_url)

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
