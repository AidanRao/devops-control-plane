import unittest
import asyncio
import json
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
    RegistryRepositoryNotFoundError,
    RegistryResponseError,
    TencentTcrPersonalRegistryClient,
    create_registry_client,
)
from app.image_registries.domain import (
    ImageNamespace,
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
    def test_catalog_and_repository_detail_hide_namespace_password(self) -> None:
        engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
        metadata.create_all(engine)
        service = ImageRegistryService(
            PostgresImageRegistryRepository(sessionmaker(bind=engine, future=True)),
            client_factory=lambda registry: FakeRegistryClient([]),
        )
        with patch.object(routes, "image_registry_service", service):
            registry = asyncio.run(
                routes.create_image_registry_endpoint(
                    routes.ImageRegistryPayload(
                        name="Aliyun API Test",
                        registry_type="aliyun_acr",
                        registry_url="api-test.registry.example.com",
                        auth_config={},
                    )
                )
            )
            namespace = asyncio.run(
                routes.create_image_namespace_endpoint(
                    routes.ImageNamespacePayload(
                        registry_id=registry.id,
                        name="personal_demos",
                        username="user",
                        password="secret",
                    )
                )
            )
            repository = asyncio.run(
                routes.create_image_repository_endpoint(
                    routes.ImageRepositoryPayload(
                        namespace_id=namespace.id,
                        name="api",
                    )
                )
            )
            catalog = asyncio.run(routes.get_image_registry_catalog_endpoint())
            detail = asyncio.run(routes.get_image_repository_endpoint(repository.id))

        self.assertTrue(catalog.items[0].namespaces[0].has_password)
        self.assertTrue(catalog.items[0].namespaces[0].is_healthy)
        self.assertTrue(
            catalog.items[0].namespaces[0].repositories[0].is_healthy
        )
        self.assertNotIn("password='secret'", str(catalog))
        self.assertNotIn("password='secret'", str(detail))
        self.assertEqual(
            detail.repository.full_name,
            "api-test.registry.example.com/personal_demos/api",
        )

    def test_registry_delete_route_is_not_registered(self) -> None:
        registered = {
            (route.path, method)
            for route in routes.router.routes
            for method in route.methods
            if "image-registries" in route.path
        }
        self.assertNotIn(
            ("/image-registries/{registry_id}", "DELETE"),
            registered,
        )

    def test_aliyun_catalog_health_status_is_unknown_before_sync(self) -> None:
        engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
        metadata.create_all(engine)
        service = ImageRegistryService(
            PostgresImageRegistryRepository(sessionmaker(bind=engine, future=True)),
            client_factory=lambda registry: FakeRegistryClient([]),
        )
        with patch.object(routes, "image_registry_service", service):
            registry = asyncio.run(
                routes.create_image_registry_endpoint(
                    routes.ImageRegistryPayload(
                        name="Aliyun",
                        registry_type="aliyun_acr",
                        registry_url="api-test.registry.example.com",
                        auth_config={},
                    )
                )
            )
            namespace = asyncio.run(
                routes.create_image_namespace_endpoint(
                    routes.ImageNamespacePayload(
                        registry_id=registry.id,
                        name="personal_demos",
                        username="user",
                        password="secret",
                    )
                )
            )
            asyncio.run(
                routes.create_image_repository_endpoint(
                    routes.ImageRepositoryPayload(
                        namespace_id=namespace.id,
                        name="api",
                    )
                )
            )
            catalog = asyncio.run(routes.get_image_registry_catalog_endpoint())

        namespace_view = catalog.items[0].namespaces[0]
        repository_view = namespace_view.repositories[0]
        self.assertEqual(namespace_view.health_status, "unknown")
        self.assertEqual(repository_view.health_status, "unknown")

    def test_remote_repository_check_endpoint_reports_missing(self) -> None:
        engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
        metadata.create_all(engine)
        service = ImageRegistryService(
            PostgresImageRegistryRepository(sessionmaker(bind=engine, future=True)),
            client_factory=lambda registry: FakeRegistryClient(
                [],
                repository_exists=False,
            ),
        )
        with patch.object(routes, "image_registry_service", service):
            registry = asyncio.run(
                routes.create_image_registry_endpoint(
                    routes.ImageRegistryPayload(
                        name="Tencent",
                        registry_type="tencent_tcr_personal",
                        registry_url="ccr.ccs.tencentyun.com",
                        auth_config={},
                    )
                )
            )
            namespace = asyncio.run(
                routes.create_image_namespace_endpoint(
                    routes.ImageNamespacePayload(
                        registry_id=registry.id,
                        name="team",
                        username="docker-user",
                        password="docker-password",
                        api_client_id="client-id",
                        api_client_secret="client-secret",
                    )
                )
            )
            response = asyncio.run(
                routes.check_remote_image_repository_endpoint(
                    routes.ImageRepositoryPayload(
                        namespace_id=namespace.id,
                        name="api",
                    )
                )
            )

        self.assertFalse(response.exists)

    def test_tencent_namespace_response_hides_api_client_secret(self) -> None:
        engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
        metadata.create_all(engine)
        service = ImageRegistryService(
            PostgresImageRegistryRepository(sessionmaker(bind=engine, future=True)),
            client_factory=lambda registry: FakeRegistryClient([]),
        )
        with patch.object(routes, "image_registry_service", service):
            registry = asyncio.run(
                routes.create_image_registry_endpoint(
                    routes.ImageRegistryPayload(
                        name="Tencent",
                        registry_type="tencent_tcr_personal",
                        registry_url="ccr.ccs.tencentyun.com",
                        auth_config={},
                    )
                )
            )
            namespace = asyncio.run(
                routes.create_image_namespace_endpoint(
                    routes.ImageNamespacePayload(
                        registry_id=registry.id,
                        name="team",
                        username="docker-user",
                        password="docker-password",
                        api_client_id="client-id",
                        api_client_secret="client-secret",
                    )
                )
            )
            repository = asyncio.run(
                routes.create_image_repository_endpoint(
                    routes.ImageRepositoryPayload(
                        namespace_id=namespace.id,
                        name="api",
                    )
                )
            )
            catalog = asyncio.run(routes.get_image_registry_catalog_endpoint())
            detail = asyncio.run(routes.get_image_repository_endpoint(repository.id))

        namespace_view = catalog.items[0].namespaces[0]
        self.assertEqual(namespace_view.username, "docker-user")
        self.assertEqual(namespace_view.api_client_id, "client-id")
        self.assertTrue(namespace_view.has_api_client_secret)
        self.assertEqual(detail.namespace.api_client_id, "client-id")
        self.assertTrue(detail.namespace.has_api_client_secret)
        self.assertNotIn("client-secret", str(catalog))
        self.assertNotIn("client-secret", str(detail))

    def test_namespace_repository_sync_endpoint_imports_missing(self) -> None:
        engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
        metadata.create_all(engine)
        service = ImageRegistryService(
            PostgresImageRegistryRepository(sessionmaker(bind=engine, future=True)),
            client_factory=lambda registry: FakeRegistryClient(
                [],
                remote_repositories=["api", "worker"],
            ),
        )
        with patch.object(routes, "image_registry_service", service):
            registry = asyncio.run(
                routes.create_image_registry_endpoint(
                    routes.ImageRegistryPayload(
                        name="Tencent",
                        registry_type="tencent_tcr_personal",
                        registry_url="ccr.ccs.tencentyun.com",
                        auth_config={},
                    )
                )
            )
            namespace = asyncio.run(
                routes.create_image_namespace_endpoint(
                    routes.ImageNamespacePayload(
                        registry_id=registry.id,
                        name="team",
                        username="docker-user",
                        password="docker-password",
                        api_client_id="client-id",
                        api_client_secret="client-secret",
                    )
                )
            )
            asyncio.run(
                routes.create_image_repository_endpoint(
                    routes.ImageRepositoryPayload(
                        namespace_id=namespace.id,
                        name="api",
                    )
                )
            )
            response = asyncio.run(
                routes.sync_namespace_image_repositories_endpoint(namespace.id)
            )

        self.assertEqual(response.created_count, 1)
        self.assertEqual(response.existing_count, 1)
        self.assertEqual([item.name for item in response.items], ["worker"])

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
        )
        self.namespace = ImageNamespace(
            id="namespace-1",
            registry_id=self.registry.id,
            name="personal_demos",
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
            self.namespace,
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

    def test_aliyun_namespace_and_repository_checks_are_noops(self) -> None:
        def fail_urlopen(request, timeout):
            raise AssertionError("Aliyun checks must not call remote APIs")

        client = AliyunAcrRegistryClient(urlopen_func=fail_urlopen)

        client.check_namespace(self.registry, self.namespace)
        client.check_repository(self.registry, self.namespace, self.repository)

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
            self.namespace,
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
            self.namespace,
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
            self.namespace,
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
            self.namespace,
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
            client.list_tag_metadata(self.registry, self.namespace, self.repository)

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
            client.list_tag_metadata(self.registry, self.namespace, self.repository)

    def test_rejects_invalid_json_response(self) -> None:
        client = AliyunAcrRegistryClient(
            urlopen_func=lambda request, timeout: FakeHttpResponse(b"not-json"),
        )

        with self.assertRaisesRegex(RegistryResponseError, "invalid JSON response"):
            client.list_tag_metadata(self.registry, self.namespace, self.repository)

    def test_maps_unauthorized_http_responses_to_authentication_error(self) -> None:
        for status in (401, 403):
            with self.subTest(status=status):
                def reject(request, timeout):
                    raise HTTPError(request.full_url, status, "denied", {}, None)

                client = AliyunAcrRegistryClient(urlopen_func=reject)

                with self.assertRaisesRegex(RegistryAuthenticationError, f"HTTP {status}"):
                    client.list_tag_metadata(self.registry, self.namespace, self.repository)

    def test_maps_url_errors_to_connection_error(self) -> None:
        def reject(request, timeout):
            raise URLError("network unavailable")

        client = AliyunAcrRegistryClient(urlopen_func=reject)

        with self.assertRaisesRegex(RegistryConnectionError, "registry connection failed"):
            client.list_tag_metadata(self.registry, self.namespace, self.repository)

    def test_maps_timeouts_to_connection_error(self) -> None:
        def reject(request, timeout):
            raise TimeoutError("timed out")

        client = AliyunAcrRegistryClient(urlopen_func=reject)

        with self.assertRaisesRegex(RegistryConnectionError, "registry connection failed"):
            client.list_tag_metadata(self.registry, self.namespace, self.repository)

    def test_maps_other_http_errors_to_response_error(self) -> None:
        def reject(request, timeout):
            raise HTTPError(request.full_url, 500, "server error", {}, None)

        client = AliyunAcrRegistryClient(urlopen_func=reject)

        with self.assertRaisesRegex(RegistryResponseError, "HTTP 500"):
            client.list_tag_metadata(self.registry, self.namespace, self.repository)

    def test_error_messages_omit_query_and_fragment(self) -> None:
        self.registry.auth_config["realm"] = (
            "https://auth.example.com/token?existing=visible&secret=sensitive#private"
        )

        def reject(request, timeout):
            raise HTTPError(request.full_url, 500, "server error", {}, None)

        client = AliyunAcrRegistryClient(urlopen_func=reject)

        with self.assertRaises(RegistryResponseError) as context:
            client.list_tag_metadata(self.registry, self.namespace, self.repository)

        message = str(context.exception)
        self.assertIn("https://auth.example.com/token", message)
        self.assertNotIn("existing", message)
        self.assertNotIn("sensitive", message)
        self.assertNotIn("private", message)
        self.assertNotIn("service=", message)
        self.assertNotIn("scope=", message)

    def test_create_registry_client_supports_provider_strategies(self) -> None:
        self.assertIsInstance(create_registry_client(self.registry), AliyunAcrRegistryClient)

        self.registry.registry_type = "tencent_tcr_personal"
        self.assertIsInstance(
            create_registry_client(self.registry),
            TencentTcrPersonalRegistryClient,
        )

        self.registry.registry_type = "unknown"
        with self.assertRaisesRegex(ValueError, "unsupported registry type: unknown"):
            create_registry_client(self.registry)


class TencentTcrPersonalRegistryClientTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = ImageRegistry(
            id="registry-tencent",
            name="Tencent",
            registry_type="tencent_tcr_personal",
            registry_url="ccr.ccs.tencentyun.com",
        )
        self.namespace = ImageNamespace(
            id="namespace-tencent",
            registry_id=self.registry.id,
            name="team",
            username="docker-user",
            password="docker-password",
            api_client_id="secret-id",
            api_client_secret="secret-key",
        )
        self.repository = ImageRepository(
            id="repository-tencent",
            registry_id=self.registry.id,
            namespace_id=self.namespace.id,
            namespace="team",
            name="api",
            registry_url=self.registry.registry_url,
        )

    def test_check_repository_sends_signed_tencent_request(self) -> None:
        requests = []

        def fake_urlopen(request, timeout):
            requests.append(request)
            return FakeHttpResponse(
                b'{"Response":{"RequestId":"req-1","Data":{"RepoInfo":['
                b'{"RepoName":"team/api"}]}}}'
            )

        client = TencentTcrPersonalRegistryClient(
            urlopen_func=fake_urlopen,
            timestamp_func=lambda: 1719820800,
        )

        client.check_repository(self.registry, self.namespace, self.repository)

        body = json.loads(requests[0].data.decode("utf-8"))
        self.assertEqual(body["RepoName"], "team/api")
        self.assertEqual(
            requests[0].get_header("X-tc-action"),
            "DescribeRepositoryOwnerPersonal",
        )
        self.assertEqual(requests[0].get_header("X-tc-region"), "ap-guangzhou")
        self.assertIn("TC3-HMAC-SHA256", requests[0].get_header("Authorization"))
        self.assertIn("Credential=secret-id/", requests[0].get_header("Authorization"))
        self.assertNotIn("secret-key", requests[0].get_header("Authorization"))
        self.assertNotIn("docker-user", requests[0].get_header("Authorization"))
        self.assertNotIn("docker-password", requests[0].get_header("Authorization"))

    def test_check_namespace_includes_required_pagination_parameters(self) -> None:
        requests = []

        def fake_urlopen(request, timeout):
            requests.append(request)
            return FakeHttpResponse(
                b'{"Response":{"RequestId":"req-1","Data":{"Namespace":"team"}}}'
            )

        TencentTcrPersonalRegistryClient(urlopen_func=fake_urlopen).check_namespace(
            self.registry,
            self.namespace,
        )

        body = json.loads(requests[0].data.decode("utf-8"))
        self.assertEqual(
            requests[0].get_header("X-tc-action"),
            "DescribeNamespacePersonal",
        )
        self.assertEqual(body["Namespace"], "team")
        self.assertEqual(body["Limit"], 100)
        self.assertEqual(body["Offset"], 0)

    def test_check_repository_includes_required_pagination_parameters(self) -> None:
        requests = []

        def fake_urlopen(request, timeout):
            requests.append(request)
            return FakeHttpResponse(
                b'{"Response":{"RequestId":"req-1","Data":{"RepoInfo":['
                b'{"RepoName":"team/api"}]}}}'
            )

        TencentTcrPersonalRegistryClient(urlopen_func=fake_urlopen).check_repository(
            self.registry,
            self.namespace,
            self.repository,
        )

        body = json.loads(requests[0].data.decode("utf-8"))
        self.assertNotIn("Namespace", body)
        self.assertEqual(body["RepoName"], "team/api")
        self.assertEqual(body["Limit"], 100)
        self.assertEqual(body["Offset"], 0)

    def test_create_and_delete_repository_use_tencent_repo_name_shape(self) -> None:
        requests = []

        def fake_urlopen(request, timeout):
            requests.append(request)
            return FakeHttpResponse(b'{"Response":{"RequestId":"req-1"}}')

        client = TencentTcrPersonalRegistryClient(urlopen_func=fake_urlopen)
        client.create_remote_repository(self.registry, self.namespace, self.repository)
        client.delete_remote_repository(self.registry, self.namespace, self.repository)

        create_body = json.loads(requests[0].data.decode("utf-8"))
        delete_body = json.loads(requests[1].data.decode("utf-8"))
        self.assertEqual(
            requests[0].get_header("X-tc-action"),
            "CreateRepositoryPersonal",
        )
        self.assertEqual(create_body["RepoName"], "team/api")
        self.assertEqual(create_body["Public"], 0)
        self.assertNotIn("Namespace", create_body)
        self.assertEqual(
            requests[1].get_header("X-tc-action"),
            "DeleteRepositoryPersonal",
        )
        self.assertEqual(delete_body, {"RepoName": "team/api"})

    def test_repository_not_found_error_maps_to_typed_error(self) -> None:
        def fake_urlopen(request, timeout):
            return FakeHttpResponse(
                b'{"Response":{"RequestId":"req-1","Error":{"Code":"ResourceNotFound.Repository","Message":"missing"}}}'
            )

        client = TencentTcrPersonalRegistryClient(urlopen_func=fake_urlopen)

        with self.assertRaisesRegex(RegistryRepositoryNotFoundError, "missing"):
            client.check_repository(self.registry, self.namespace, self.repository)

    def test_empty_repository_owner_response_maps_to_not_found(self) -> None:
        def fake_urlopen(request, timeout):
            return FakeHttpResponse(
                b'{"Response":{"RequestId":"req-1","Data":{"RepoInfo":[]}}}'
            )

        client = TencentTcrPersonalRegistryClient(urlopen_func=fake_urlopen)

        with self.assertRaisesRegex(
            RegistryRepositoryNotFoundError,
            "team/api",
        ):
            client.check_repository(self.registry, self.namespace, self.repository)

    def test_describe_image_personal_maps_tags(self) -> None:
        requests = []

        def fake_urlopen(request, timeout):
            requests.append(request)
            return FakeHttpResponse(
                b'{"Response":{"RequestId":"req-1","Data":{"TagInfo":['
                b'{"TagName":"v1","Digest":"sha256:abc","SizeByte":2048,'
                b'"OS":"linux","Architecture":"amd64",'
                b'"CreationTime":"2026-07-02T10:00:00Z"}]}}}'
            )

        tags = TencentTcrPersonalRegistryClient(
            urlopen_func=fake_urlopen,
        ).list_tag_metadata(
            self.registry,
            self.namespace,
            self.repository,
        )

        body = json.loads(requests[0].data.decode("utf-8"))
        self.assertEqual(body["RepoName"], "team/api")
        self.assertNotIn("Namespace", body)
        self.assertEqual(body["Limit"], 100)
        self.assertEqual(body["Offset"], 0)
        self.assertEqual([tag.tag for tag in tags], ["v1"])
        self.assertEqual(tags[0].platforms[0].digest, "sha256:abc")
        self.assertEqual(tags[0].platforms[0].platform, "linux/amd64")
        self.assertEqual(tags[0].platforms[0].size_bytes, 2048)
        self.assertEqual(
            tags[0].platforms[0].created_at,
            datetime(2026, 7, 2, 10, 0, tzinfo=timezone.utc),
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

    def save_namespace(
        self,
        registry: ImageRegistry,
        name: str = "personal_demos",
    ) -> ImageNamespace:
        return self.repository.save_namespace(
            ImageNamespace(
                id=f"{registry.id}-{name}",
                registry_id=registry.id,
                name=name,
            )
        )

    def test_persists_namespace_credentials_and_repository_uses_namespace(self) -> None:
        registry = self.repository.save_registry(
            ImageRegistry(
                id="registry-1",
                name="Aliyun",
                registry_type="aliyun_acr",
                registry_url="crpi.example.com",
            )
        )
        namespace = self.repository.save_namespace(
            ImageNamespace(
                id="namespace-1",
                registry_id=registry.id,
                name="personal_demos",
                username="user",
                password="secret",
                is_healthy=True,
                last_checked_at=datetime(2026, 6, 24, 10, 0, tzinfo=timezone.utc),
            )
        )

        image_repository = self.repository.save_repository(namespace.id, "api")
        reloaded_namespace = self.repository.get_namespace(namespace.id)

        self.assertEqual(reloaded_namespace.username, "user")
        self.assertEqual(reloaded_namespace.password, "secret")
        self.assertTrue(reloaded_namespace.is_healthy)
        self.assertEqual(
            reloaded_namespace.last_checked_at,
            datetime(2026, 6, 24, 10, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(image_repository.namespace_id, namespace.id)
        self.assertEqual(image_repository.registry_id, registry.id)
        self.assertEqual(
            image_repository.full_name,
            "crpi.example.com/personal_demos/api",
        )

    def test_namespace_persists_api_credentials(self) -> None:
        registry = self.repository.save_registry(
            ImageRegistry(
                id="registry-tencent",
                name="Tencent",
                registry_type="tencent_tcr_personal",
                registry_url="ccr.ccs.tencentyun.com",
            )
        )
        namespace = self.repository.save_namespace(
            ImageNamespace(
                id="namespace-tencent",
                registry_id=registry.id,
                name="team",
                username="docker-user",
                password="docker-password",
                api_client_id="client-id",
                api_client_secret="client-secret",
            )
        )

        reloaded_namespace = self.repository.get_namespace(namespace.id)

        self.assertEqual(reloaded_namespace.username, "docker-user")
        self.assertEqual(reloaded_namespace.password, "docker-password")
        self.assertEqual(reloaded_namespace.api_client_id, "client-id")
        self.assertEqual(reloaded_namespace.api_client_secret, "client-secret")

    def test_updates_namespace_and_repository_health(self) -> None:
        registry = self.repository.save_registry(
            ImageRegistry(
                id="registry-health",
                name="Aliyun",
                registry_type="aliyun_acr",
                registry_url="health.example.com",
            )
        )
        checked_at = datetime(2026, 6, 24, 10, 0, tzinfo=timezone.utc)
        namespace = self.repository.save_namespace(
            ImageNamespace(
                id="namespace-health",
                registry_id=registry.id,
                name="billing",
                is_healthy=True,
                last_checked_at=checked_at,
            )
        )
        image_repository = self.repository.save_repository(
            namespace.id,
            "api",
            is_healthy=True,
            last_checked_at=checked_at,
        )
        failed_at = datetime(2026, 6, 24, 10, 10, tzinfo=timezone.utc)

        self.repository.update_namespace_health(namespace.id, False, failed_at)
        self.repository.update_repository_health(image_repository.id, False, failed_at)

        self.assertFalse(self.repository.get_namespace(namespace.id).is_healthy)
        self.assertEqual(
            self.repository.get_namespace(namespace.id).last_checked_at,
            failed_at,
        )
        self.assertFalse(self.repository.get_repository(image_repository.id).is_healthy)
        self.assertEqual(
            self.repository.get_repository(image_repository.id).last_checked_at,
            failed_at,
        )

    def test_repository_requires_existing_namespace(self) -> None:
        with self.assertRaisesRegex(KeyError, "image namespace not found"):
            self.repository.save_repository("missing", "api")

    def test_replaces_and_reloads_tag_platform_metadata(self) -> None:
        registry = self.repository.save_registry(
            ImageRegistry(
                id="registry-platforms",
                name="Aliyun",
                registry_type="aliyun_acr",
                registry_url="crpi.platforms.example.com",
            )
        )
        namespace = self.save_namespace(registry)
        image_repository = self.repository.save_repository(
            namespace.id,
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
        namespace = self.save_namespace(registry)
        image_repository = self.repository.save_repository(namespace.id, "api")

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
        namespace = self.save_namespace(registry)
        image_repository = self.repository.save_repository(namespace.id, "api")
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
        namespace = self.save_namespace(registry)
        image_repository = self.repository.save_repository(namespace.id, "api")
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
            namespace.id,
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
        namespace = self.save_namespace(registry)
        image_repository = self.repository.save_repository(namespace.id, "api")

        with self.assertRaises(IntegrityError):
            self.repository.replace_tags(
                image_repository.id,
                [ImageTagMetadata(tag="latest"), ImageTagMetadata(tag="latest")],
            )


class FakeRegistryClient:
    def __init__(
        self,
        tags: list[ImageTagMetadata],
        remote_repositories: list[str] | None = None,
        repository_exists: bool = True,
    ) -> None:
        self.tags = tags
        self.remote_repositories = remote_repositories or []
        self.repository_exists = repository_exists
        self.checked_namespaces: list[ImageNamespace] = []
        self.checked_repositories: list[ImageRepository] = []
        self.created_remote_repositories: list[str] = []
        self.deleted_remote_repositories: list[str] = []

    def check_namespace(self, registry: ImageRegistry, namespace: ImageNamespace) -> None:
        self.checked_namespaces.append(namespace)

    def check_repository(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> None:
        self.checked_repositories.append(repository)
        if not self.repository_exists:
            raise RegistryRepositoryNotFoundError("remote repository not found")

    def create_remote_repository(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> None:
        self.created_remote_repositories.append(repository.name)

    def delete_remote_repository(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> None:
        self.deleted_remote_repositories.append(repository.name)

    def list_remote_repositories(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
    ) -> list[str]:
        return list(self.remote_repositories)

    def list_tag_metadata(self, registry: ImageRegistry, namespace: ImageNamespace, repository):
        return self.tags


class FailingRegistryClient:
    def check_namespace(self, registry: ImageRegistry, namespace: ImageNamespace) -> None:
        raise RegistryAuthenticationError("invalid namespace credentials")

    def check_repository(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> None:
        raise RegistryResponseError("repository not found")

    def list_tag_metadata(self, registry: ImageRegistry, namespace: ImageNamespace, repository):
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

    def test_namespace_update_preserves_password_when_password_is_empty(self) -> None:
        registry = self.service.create_registry("Aliyun", "aliyun_acr", "crpi.example.com")
        namespace = self.service.create_namespace(
            registry.id,
            "billing",
            "user",
            "secret",
            api_client_id="client-id",
            api_client_secret="client-secret",
        )

        updated = self.service.update_namespace(
            namespace.id,
            registry.id,
            "billing-renamed",
            "new-user",
            "",
            api_client_id="new-client-id",
            api_client_secret="",
        )

        self.assertEqual(updated.username, "new-user")
        self.assertEqual(updated.password, "secret")
        self.assertEqual(updated.api_client_id, "new-client-id")
        self.assertEqual(updated.api_client_secret, "client-secret")

    def test_remote_repository_check_returns_boolean(self) -> None:
        holder = {}
        self.service.client_factory = lambda registry: holder.setdefault(
            "client",
            FakeRegistryClient([], repository_exists=False),
        )
        registry = self.service.create_registry(
            "Tencent",
            "tencent_tcr_personal",
            "ccr.ccs.tencentyun.com",
        )
        namespace = self.service.create_namespace(
            registry.id,
            "team",
            "client-id",
            "client-secret",
        )

        self.assertFalse(self.service.remote_repository_exists(namespace.id, "api"))

    def test_remote_repository_create_and_delete_delegate_to_client(self) -> None:
        holder = {}
        self.service.client_factory = lambda registry: holder.setdefault(
            "client",
            FakeRegistryClient([]),
        )
        registry = self.service.create_registry(
            "Tencent",
            "tencent_tcr_personal",
            "ccr.ccs.tencentyun.com",
        )
        namespace = self.service.create_namespace(
            registry.id,
            "team",
            "client-id",
            "client-secret",
        )
        repository = self.service.create_repository(namespace.id, "api")

        self.service.create_remote_repository(namespace.id, "worker")
        self.service.delete_remote_repository(repository.id)

        client = holder["client"]
        self.assertEqual(client.created_remote_repositories, ["worker"])
        self.assertEqual(client.deleted_remote_repositories, ["api"])

    def test_sync_namespace_repositories_imports_missing_remote_repositories(self) -> None:
        holder = {}
        self.service.client_factory = lambda registry: holder.setdefault(
            "client",
            FakeRegistryClient([], remote_repositories=["api", "worker"]),
        )
        registry = self.service.create_registry(
            "Tencent",
            "tencent_tcr_personal",
            "ccr.ccs.tencentyun.com",
        )
        namespace = self.service.create_namespace(
            registry.id,
            "team",
            "client-id",
            "client-secret",
        )
        existing = self.service.create_repository(namespace.id, "api")

        result = self.service.sync_namespace_repositories(namespace.id)

        self.assertEqual(result.created_count, 1)
        self.assertEqual(result.existing_count, 1)
        self.assertEqual([item.name for item in result.repositories], ["worker"])
        self.assertEqual(self.service.get_repository(existing.id).name, "api")

    def test_failed_namespace_check_does_not_create_or_update_namespace(self) -> None:
        registry = self.service.create_registry("Aliyun", "aliyun_acr", "crpi.example.com")
        self.service.client_factory = lambda registry: FailingRegistryClient()

        with self.assertRaisesRegex(
            RegistryAuthenticationError,
            "invalid namespace credentials",
        ):
            self.service.create_namespace(registry.id, "billing", "bad", "bad")

        self.assertEqual(self.service.list_namespaces(registry.id), [])

        self.service.client_factory = lambda registry: FakeRegistryClient([])
        namespace = self.service.create_namespace(
            registry.id,
            "billing",
            "good",
            "secret",
        )
        self.service.client_factory = lambda registry: FailingRegistryClient()

        with self.assertRaises(RegistryAuthenticationError):
            self.service.update_namespace(
                namespace.id,
                registry.id,
                "billing-renamed",
                "bad",
                "bad",
            )

        unchanged = self.service.get_namespace(namespace.id)
        self.assertEqual(unchanged.name, "billing")
        self.assertEqual(unchanged.username, "good")

    def test_failed_repository_check_does_not_create_or_update_repository(self) -> None:
        registry = self.service.create_registry("Aliyun", "aliyun_acr", "crpi.example.com")
        namespace = self.service.create_namespace(registry.id, "billing", "good", "secret")
        self.service.client_factory = lambda registry: FailingRegistryClient()

        with self.assertRaisesRegex(RegistryResponseError, "repository not found"):
            self.service.create_repository(namespace.id, "missing")

        self.assertEqual(self.service.list_repositories(), [])

    def test_non_empty_namespace_cannot_be_deleted(self) -> None:
        registry = self.service.create_registry("Aliyun", "aliyun_acr", "crpi.example.com")
        namespace = self.service.create_namespace(registry.id, "billing", "user", "secret")
        self.service.create_repository(namespace.id, "api")

        with self.assertRaisesRegex(ValueError, "image namespace contains repositories"):
            self.service.delete_namespace(namespace.id)

    def test_creates_registry_and_repository_then_resolves_image(self) -> None:
        registry = self.service.create_registry(
            name="Aliyun",
            registry_type="aliyun_acr",
            registry_url="crpi.example.com",
        )
        namespace = self.service.create_namespace(
            registry.id,
            "personal_demos",
            "user",
            "secret",
        )
        image_repository = self.service.create_repository(namespace.id, "api")

        self.assertEqual(self.service.resolve_repository_full_name(image_repository.id), "crpi.example.com/personal_demos/api")
        self.assertEqual(self.service.find_repository_for_image("crpi.example.com/personal_demos/api:latest").id, image_repository.id)

    def test_sync_tags_uses_registry_client_and_persists_metadata(self) -> None:
        registry = self.service.create_registry("Aliyun", "aliyun_acr", "crpi.example.com")
        namespace = self.service.create_namespace(registry.id, "personal_demos")
        image_repository = self.service.create_repository(namespace.id, "api")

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
        namespace = self.service.create_namespace(registry.id, "personal_demos")
        image_repository = self.service.create_repository(
            namespace.id,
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
        self.assertFalse(self.service.get_repository(image_repository.id).is_healthy)
        self.assertTrue(self.service.get_namespace(namespace.id).is_healthy)

    def test_authentication_failure_marks_namespace_and_repository_unhealthy(self) -> None:
        registry = self.service.create_registry("Aliyun", "aliyun_acr", "crpi.example.com")
        namespace = self.service.create_namespace(registry.id, "billing", "user", "secret")
        image_repository = self.service.create_repository(namespace.id, "api")

        class AuthenticationFailingClient(FakeRegistryClient):
            def list_tag_metadata(self, registry, namespace, repository):
                raise RegistryAuthenticationError("invalid namespace credentials")

        self.service.client_factory = lambda registry: AuthenticationFailingClient([])

        with self.assertRaises(RegistryAuthenticationError):
            self.service.sync_tags(image_repository.id)

        self.assertFalse(self.service.get_namespace(namespace.id).is_healthy)
        self.assertFalse(self.service.get_repository(image_repository.id).is_healthy)

    def test_update_repository_changes_namespace_and_name_without_changing_id(self) -> None:
        registry = self.service.create_registry("Aliyun", "aliyun_acr", "crpi.example.com")
        first_namespace = self.service.create_namespace(registry.id, "personal_demos")
        second_namespace = self.service.create_namespace(registry.id, "personal_tools")
        image_repository = self.service.create_repository(first_namespace.id, "api")

        updated = self.service.update_repository(
            image_repository.id,
            second_namespace.id,
            "worker",
        )

        self.assertEqual(updated.id, image_repository.id)
        self.assertEqual(updated.namespace, "personal_tools")
        self.assertEqual(updated.name, "worker")
        self.assertEqual(updated.full_name, "crpi.example.com/personal_tools/worker")

    def test_update_repository_requires_existing_repository(self) -> None:
        registry = self.service.create_registry("Aliyun", "aliyun_acr", "crpi.example.com")
        namespace = self.service.create_namespace(registry.id, "personal_demos")

        with self.assertRaisesRegex(KeyError, "image repository not found"):
            self.service.update_repository("missing", namespace.id, "api")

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

    def test_update_registry_changes_provider_configuration(self) -> None:
        registry = self.service.create_registry(
            "Aliyun",
            "aliyun_acr",
            "crpi.example.com",
            auth_config={"realm": "https://old.example.com/token"},
        )

        updated = self.service.update_registry(
            registry.id,
            "Aliyun Updated",
            "aliyun_acr",
            "crpi.example.com",
            auth_config={"realm": "https://new.example.com/token"},
        )

        self.assertEqual(
            updated.auth_config,
            {"realm": "https://new.example.com/token"},
        )


class ImageRegistrySyncSchedulerTests(unittest.IsolatedAsyncioTestCase):
    async def test_runs_immediately_isolates_failures_and_starts_once(self) -> None:
        from app.image_registries.scheduler import ImageRegistrySyncScheduler

        class Repository:
            def __init__(self, repository_id: str) -> None:
                self.id = repository_id

        class Service:
            def __init__(self) -> None:
                self.synced: list[str] = []

            def list_repositories(self):
                return [Repository("good"), Repository("bad"), Repository("later")]

            def sync_tags(self, repository_id: str):
                self.synced.append(repository_id)
                if repository_id == "bad":
                    raise RegistryResponseError("failed")

        service = Service()
        scheduler = ImageRegistrySyncScheduler(
            service,
            interval_seconds=3600,
            max_concurrency=2,
        )

        scheduler.start()
        first_task = scheduler._task
        scheduler.start()
        await asyncio.sleep(0.05)

        self.assertIs(scheduler._task, first_task)
        self.assertCountEqual(service.synced, ["good", "bad", "later"])

        await scheduler.stop()
        self.assertIsNone(scheduler._task)
