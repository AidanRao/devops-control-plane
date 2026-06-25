from __future__ import annotations

import base64
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Callable, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from .domain import (
    ImageNamespace,
    ImagePlatformMetadata,
    ImageRegistry,
    ImageRepository,
    ImageTagMetadata,
)


ACCEPT_MANIFESTS = ", ".join(
    [
        "application/vnd.docker.distribution.manifest.v2+json",
        "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
        "application/vnd.oci.image.index.v1+json",
    ]
)
DEFAULT_ALIYUN_REALM = "https://dockerauth.cn-hangzhou.aliyuncs.com/auth"


class RegistryClientError(Exception):
    pass


class RegistryAuthenticationError(RegistryClientError):
    pass


class RegistryConnectionError(RegistryClientError):
    pass


class RegistryResponseError(RegistryClientError):
    pass


class RegistryRepositoryNotFoundError(RegistryResponseError):
    pass


class RegistryClient(Protocol):
    def check_namespace(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
    ) -> None: ...

    def check_repository(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> None: ...

    def list_tag_metadata(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> list[ImageTagMetadata]: ...


class DockerManifestInspector:
    def __init__(
        self,
        fetch_manifest: Callable[[str], dict],
        fetch_blob: Callable[[str], dict],
        max_workers: int = 8,
    ) -> None:
        self._fetch_manifest = fetch_manifest
        self._fetch_blob = fetch_blob
        self._max_workers = max(1, max_workers)

    def inspect(self, tag: str) -> ImageTagMetadata:
        manifest = self._fetch_manifest(tag)
        if not self._is_index(manifest):
            return ImageTagMetadata(
                tag=tag,
                platforms=[self._inspect_manifest(manifest, tag, "-")],
            )

        candidates = self._valid_manifests(manifest)
        if not candidates:
            raise RegistryResponseError("manifest index has no valid platform")
        return ImageTagMetadata(
            tag=tag,
            platforms=self._inspect_index(tag, candidates),
        )

    def _inspect_index(
        self,
        tag: str,
        candidates: list[dict],
    ) -> list[ImagePlatformMetadata]:
        with ThreadPoolExecutor(
            max_workers=min(self._max_workers, len(candidates))
        ) as executor:
            return list(
                executor.map(
                    lambda item: self._inspect_candidate(tag, item),
                    candidates,
                )
            )

    def _inspect_candidate(
        self,
        tag: str,
        item: dict,
    ) -> ImagePlatformMetadata:
        return self._inspect_manifest(
            self._fetch_manifest(item["digest"]),
            tag,
            self._platform_name(item["platform"]),
        )

    def _inspect_manifest(
        self,
        manifest: dict,
        tag: str,
        platform: str,
    ) -> ImagePlatformMetadata:
        config_digest = (manifest.get("config") or {}).get("digest") or ""
        size_bytes = sum(int(layer.get("size") or 0) for layer in manifest.get("layers") or [])
        created_at = None
        if config_digest:
            created = self._fetch_blob(config_digest).get("created")
            if created:
                try:
                    created_at = datetime.fromisoformat(str(created).replace("Z", "+00:00"))
                except ValueError as exc:
                    raise RegistryResponseError(
                        f"invalid created time for image tag {tag}"
                    ) from exc
                if created_at.tzinfo is None:
                    created_at = created_at.replace(tzinfo=timezone.utc)

        return ImagePlatformMetadata(
            digest=config_digest,
            platform=platform,
            size_bytes=size_bytes,
            created_at=created_at,
        )

    @staticmethod
    def _is_index(manifest: dict) -> bool:
        media_type = manifest.get("mediaType") or ""
        return "manifest.list" in media_type or "image.index" in media_type

    @staticmethod
    def _valid_manifests(manifest: dict) -> list[dict]:
        return [
            item
            for item in manifest.get("manifests") or []
            if (item.get("platform") or {}).get("os") not in (None, "unknown")
            and (item.get("platform") or {}).get("architecture") not in (None, "unknown")
            and item.get("digest")
        ]

    @staticmethod
    def _platform_name(platform: dict) -> str:
        parts = [str(platform["os"]), str(platform["architecture"])]
        if platform.get("variant"):
            parts.append(str(platform["variant"]))
        return "/".join(parts)


class AliyunAcrRegistryClient:
    def __init__(
        self,
        urlopen_func: Callable = urlopen,
        timeout_seconds: int = 30,
        max_workers: int = 8,
    ) -> None:
        self._urlopen = urlopen_func
        self._timeout_seconds = timeout_seconds
        self._max_workers = max(1, max_workers)

    def list_tag_metadata(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> list[ImageTagMetadata]:
        token = self._fetch_token(registry, namespace, repository)
        namespace = quote(repository.namespace, safe="")
        repository_name = quote(repository.name, safe="")
        repository_path = f"{namespace}/{repository_name}"
        base_url = f"https://{registry.registry_url}/v2/{repository_path}"
        tags_payload = self._get_json(f"{base_url}/tags/list", token)
        tags = tags_payload.get("tags") or []
        if not isinstance(tags, list):
            raise RegistryResponseError("registry tags response must contain a list")

        inspector = DockerManifestInspector(
            fetch_manifest=lambda ref: self._get_json(
                f"{base_url}/manifests/{quote(ref, safe=':')}",
                token,
                accept=ACCEPT_MANIFESTS,
            ),
            fetch_blob=lambda digest: self._get_json(
                f"{base_url}/blobs/{quote(digest, safe=':')}",
                token,
            ),
            max_workers=self._max_workers,
        )
        return self._inspect_tags(
            [str(tag) for tag in tags if str(tag)],
            inspector,
        )

    def check_namespace(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
    ) -> None:
        self._fetch_token_for_scope(
            registry,
            namespace,
            f"repository:{namespace.name}/*:pull",
        )

    def check_repository(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> None:
        token = self._fetch_token(registry, namespace, repository)
        namespace_name = quote(repository.namespace, safe="")
        repository_name = quote(repository.name, safe="")
        payload = self._get_json(
            f"https://{registry.registry_url}/v2/{namespace_name}/{repository_name}/tags/list",
            token,
        )
        tags = payload.get("tags")
        if tags is not None and not isinstance(tags, list):
            raise RegistryResponseError("registry tags response must contain a list")

    def _inspect_tags(
        self,
        tags: list[str],
        inspector: DockerManifestInspector,
    ) -> list[ImageTagMetadata]:
        if not tags:
            return []
        with ThreadPoolExecutor(
            max_workers=min(self._max_workers, len(tags))
        ) as executor:
            return list(executor.map(inspector.inspect, tags))

    def _fetch_token(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> str:
        return self._fetch_token_for_scope(
            registry,
            namespace,
            f"repository:{repository.namespace}/{repository.name}:pull",
        )

    def _fetch_token_for_scope(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        scope: str,
    ) -> str:
        realm = registry.auth_config.get("realm") or DEFAULT_ALIYUN_REALM
        service = registry.auth_config.get("service") or self._default_service(registry.registry_url)
        token_url = self._token_url(realm, service, scope)
        credentials = f"{namespace.username}:{namespace.password}".encode("utf-8")
        basic_token = base64.b64encode(credentials).decode("ascii")
        payload = self._request_json(
            Request(
                token_url,
                headers={"Authorization": f"Basic {basic_token}"},
                method="GET",
            )
        )
        token = payload.get("token") or payload.get("access_token")
        if not isinstance(token, str) or not token:
            raise RegistryResponseError("token response did not include a token")
        return token

    def _get_json(
        self,
        url: str,
        token: str,
        accept: str = "application/json",
    ) -> dict:
        return self._request_json(
            Request(
                url,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": accept,
                },
                method="GET",
            )
        )

    def _request_json(self, request: Request) -> dict:
        display_url = self._display_url(request.full_url)
        try:
            with self._urlopen(request, timeout=self._timeout_seconds) as response:
                body = response.read()
        except HTTPError as exc:
            if exc.code in (401, 403):
                error_type = RegistryAuthenticationError
            elif exc.code == 404:
                error_type = RegistryRepositoryNotFoundError
            else:
                error_type = RegistryResponseError
            raise error_type(f"registry request failed for {display_url}: HTTP {exc.code}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise RegistryConnectionError(f"registry connection failed for {display_url}") from exc

        if not body:
            raise RegistryResponseError(f"empty response from {display_url}")
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RegistryResponseError(f"invalid JSON response from {display_url}") from exc
        if not isinstance(payload, dict):
            raise RegistryResponseError(f"JSON response from {display_url} must be an object")
        return payload

    @staticmethod
    def _token_url(realm: str, service: str, scope: str) -> str:
        parts = urlsplit(realm)
        query_items = [
            (key, value)
            for key, value in parse_qsl(parts.query, keep_blank_values=True)
            if key not in {"service", "scope"}
        ]
        query_items.extend([("service", service), ("scope", scope)])
        return urlunsplit(
            (parts.scheme, parts.netloc, parts.path, urlencode(query_items), "")
        )

    @staticmethod
    def _display_url(url: str) -> str:
        parts = urlsplit(url)
        return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))

    @staticmethod
    def _default_service(registry_url: str) -> str:
        match = re.search(r"\.([a-z]{2}-[a-z0-9-]+)\.", registry_url)
        if match is None:
            raise ValueError("unable to derive Aliyun region from registry URL")
        return f"registry.aliyuncs.com:{match.group(1)}:26842"


def create_registry_client(registry: ImageRegistry) -> RegistryClient:
    if registry.registry_type == "aliyun_acr":
        return AliyunAcrRegistryClient()
    raise ValueError(f"unsupported registry type: {registry.registry_type}")
