from __future__ import annotations

import base64
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from ...modules.image_registries.domain import ImageNamespace, ImageRegistry, ImageRepository, ImageTagMetadata
from .base import (
    RegistryAuthenticationError,
    RegistryConnectionError,
    RegistryRepositoryNotFoundError,
    RegistryResponseError,
    UnsupportedRegistryOperationError,
)
from .docker import ACCEPT_MANIFESTS, DockerManifestInspector


DEFAULT_ALIYUN_REALM = "https://dockerauth.cn-hangzhou.aliyuncs.com/auth"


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

    def resolve_tag_digest(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
        tag: str,
    ) -> str:
        token = self._fetch_token(registry, namespace, repository)
        repository_path = (
            f"{quote(repository.namespace, safe='')}/"
            f"{quote(repository.name, safe='')}"
        )
        url = (
            f"https://{registry.registry_url}/v2/{repository_path}/manifests/"
            f"{quote(tag, safe='')}"
        )
        body = self._request_body(
            Request(
                url,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": ACCEPT_MANIFESTS,
                },
                method="GET",
            )
        )
        return f"sha256:{hashlib.sha256(body).hexdigest()}"

    def check_namespace(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
    ) -> None:
        return None

    def check_repository(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> None:
        return None

    def create_remote_repository(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> None:
        raise UnsupportedRegistryOperationError(
            "remote repository creation is not supported for Aliyun ACR"
        )

    def delete_remote_repository(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> None:
        raise UnsupportedRegistryOperationError(
            "remote repository deletion is not supported for Aliyun ACR"
        )

    def list_remote_repositories(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
    ) -> list[str]:
        raise UnsupportedRegistryOperationError(
            "remote repository listing is not supported for Aliyun ACR"
        )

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
        service = registry.auth_config.get("service") or self._default_service(
            registry.registry_url
        )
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
        body = self._request_body(request)
        display_url = self._display_url(request.full_url)
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RegistryResponseError(
                f"invalid JSON response from {display_url}"
            ) from exc
        if not isinstance(payload, dict):
            raise RegistryResponseError(
                f"JSON response from {display_url} must be an object"
            )
        return payload

    def _request_body(self, request: Request) -> bytes:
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
            raise error_type(
                f"registry request failed for {display_url}: HTTP {exc.code}"
            ) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise RegistryConnectionError(
                f"registry connection failed for {display_url}"
            ) from exc

        if not body:
            raise RegistryResponseError(f"empty response from {display_url}")
        return body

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
