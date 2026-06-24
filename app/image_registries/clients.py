from __future__ import annotations

import base64
import json
import re
from datetime import datetime
from typing import Callable, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .domain import ImageRegistry, ImageRepository, ImageTagMetadata


ACCEPT_MANIFESTS = ", ".join(
    [
        "application/vnd.docker.distribution.manifest.v2+json",
        "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
        "application/vnd.oci.image.index.v1+json",
    ]
)
DEFAULT_ALIYUN_REALM = "https://dockerauth.cn-hangzhou.aliyuncs.com/auth"


class RegistryClient(Protocol):
    def list_tag_metadata(
        self,
        registry: ImageRegistry,
        repository: ImageRepository,
    ) -> list[ImageTagMetadata]: ...


class DockerManifestInspector:
    def __init__(
        self,
        fetch_manifest: Callable[[str], dict],
        fetch_blob: Callable[[str], dict],
    ) -> None:
        self._fetch_manifest = fetch_manifest
        self._fetch_blob = fetch_blob

    def inspect(self, tag: str) -> ImageTagMetadata:
        manifest = self._fetch_manifest(tag)
        platform = "-"

        if self._is_index(manifest):
            selected = self._select_manifest(manifest)
            if selected is None:
                raise ValueError("manifest index has no valid platform")
            platform_data = selected["platform"]
            platform = f"{platform_data['os']}/{platform_data['architecture']}"
            manifest = self._fetch_manifest(selected["digest"])

        config_digest = (manifest.get("config") or {}).get("digest") or ""
        size_bytes = sum(int(layer.get("size") or 0) for layer in manifest.get("layers") or [])
        created_at = None
        if config_digest:
            created = self._fetch_blob(config_digest).get("created")
            if created:
                try:
                    created_at = datetime.fromisoformat(str(created).replace("Z", "+00:00"))
                except ValueError as exc:
                    raise ValueError(f"invalid created time for image tag {tag}") from exc

        return ImageTagMetadata(
            tag=tag,
            digest=config_digest,
            size_bytes=size_bytes,
            created_at=created_at,
            platform=platform,
        )

    @staticmethod
    def _is_index(manifest: dict) -> bool:
        media_type = manifest.get("mediaType") or ""
        return "manifest.list" in media_type or "image.index" in media_type

    @staticmethod
    def _select_manifest(manifest: dict) -> dict | None:
        candidates = [
            item
            for item in manifest.get("manifests") or []
            if (item.get("platform") or {}).get("os") not in (None, "unknown")
            and (item.get("platform") or {}).get("architecture") not in (None, "unknown")
            and item.get("digest")
        ]
        for os_name, architecture in (("linux", "amd64"), ("linux", "arm64")):
            for item in candidates:
                platform = item["platform"]
                if platform["os"] == os_name and platform["architecture"] == architecture:
                    return item
        return candidates[0] if candidates else None


class AliyunAcrRegistryClient:
    def __init__(
        self,
        urlopen_func: Callable = urlopen,
        timeout_seconds: int = 30,
    ) -> None:
        self._urlopen = urlopen_func
        self._timeout_seconds = timeout_seconds

    def list_tag_metadata(
        self,
        registry: ImageRegistry,
        repository: ImageRepository,
    ) -> list[ImageTagMetadata]:
        token = self._fetch_token(registry, repository)
        repository_path = f"{repository.namespace}/{repository.name}"
        base_url = f"https://{registry.registry_url}/v2/{repository_path}"
        tags_payload = self._get_json(f"{base_url}/tags/list", token)
        tags = tags_payload.get("tags") or []
        if not isinstance(tags, list):
            raise ValueError("registry tags response must contain a list")

        inspector = DockerManifestInspector(
            fetch_manifest=lambda ref: self._get_json(
                f"{base_url}/manifests/{ref}",
                token,
                accept=ACCEPT_MANIFESTS,
            ),
            fetch_blob=lambda digest: self._get_json(
                f"{base_url}/blobs/{digest}",
                token,
            ),
        )
        return [inspector.inspect(str(tag)) for tag in tags if str(tag)]

    def _fetch_token(
        self,
        registry: ImageRegistry,
        repository: ImageRepository,
    ) -> str:
        realm = registry.auth_config.get("realm") or DEFAULT_ALIYUN_REALM
        service = registry.auth_config.get("service") or self._default_service(registry.registry_url)
        query = urlencode(
            {
                "service": service,
                "scope": f"repository:{repository.namespace}/{repository.name}:pull",
            }
        )
        credentials = f"{registry.username}:{registry.password}".encode("utf-8")
        basic_token = base64.b64encode(credentials).decode("ascii")
        payload = self._request_json(
            Request(
                f"{realm}?{query}",
                headers={"Authorization": f"Basic {basic_token}"},
                method="GET",
            )
        )
        token = payload.get("token") or payload.get("access_token")
        if not isinstance(token, str) or not token:
            raise ValueError("token response did not include a token")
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
        try:
            with self._urlopen(request, timeout=self._timeout_seconds) as response:
                body = response.read()
        except (HTTPError, URLError, OSError) as exc:
            raise ValueError(f"registry request failed for {request.full_url}: {exc}") from exc

        if not body:
            raise ValueError(f"empty response from {request.full_url}")
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"invalid JSON response from {request.full_url}") from exc
        if not isinstance(payload, dict):
            raise ValueError(f"JSON response from {request.full_url} must be an object")
        return payload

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
