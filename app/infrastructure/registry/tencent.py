from __future__ import annotations

import hashlib
import hmac
import json
import re
from datetime import datetime, timezone
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from ...modules.image_registries.domain import (
    ImageNamespace,
    ImagePlatformMetadata,
    ImageRegistry,
    ImageRepository,
    ImageTagMetadata,
)
from .base import (
    RegistryAuthenticationError,
    RegistryConnectionError,
    RegistryRepositoryNotFoundError,
    RegistryResponseError,
)


TENCENT_ENDPOINT = "https://tcr.tencentcloudapi.com"
TENCENT_HOST = "tcr.tencentcloudapi.com"
TENCENT_REGION = "ap-guangzhou"
TENCENT_SERVICE = "tcr"
TENCENT_VERSION = "2019-09-24"
TENCENT_PAGE_LIMIT = 100


class TencentTcrPersonalRegistryClient:
    def __init__(
        self,
        urlopen_func: Callable = urlopen,
        timeout_seconds: int = 30,
        timestamp_func: Callable[[], int] | None = None,
    ) -> None:
        self._urlopen = urlopen_func
        self._timeout_seconds = timeout_seconds
        self._timestamp_func = timestamp_func

    def check_namespace(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
    ) -> None:
        self._call(
            namespace,
            "DescribeNamespacePersonal",
            self._page_payload(Namespace=namespace.name),
        )

    def check_repository(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> None:
        payload = self._call(
            namespace,
            "DescribeRepositoryOwnerPersonal",
            self._page_payload(RepoName=self._repo_name(repository)),
        )
        data = self._response_items(payload, "RepoInfo", "RepositoryList", "Items")
        if not self._contains_repository(data, repository):
            raise RegistryRepositoryNotFoundError(
                f"Tencent registry resource not found for "
                f"{self._repo_name(repository)}"
            )

    def create_remote_repository(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> None:
        self._call(
            namespace,
            "CreateRepositoryPersonal",
            {
                "RepoName": self._repo_name(repository),
                "Public": 0,
                "Description": "",
            },
        )

    def delete_remote_repository(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> None:
        self._call(
            namespace,
            "DeleteRepositoryPersonal",
            {"RepoName": self._repo_name(repository)},
        )

    def list_remote_repositories(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
    ) -> list[str]:
        payload = self._call(
            namespace,
            "DescribeRepositoryOwnerPersonal",
            self._page_payload(RepoName=namespace.name),
        )
        data = self._response_items(payload, "RepoInfo", "RepositoryList", "Items")
        names: list[str] = []
        for item in data:
            if isinstance(item, str):
                name = self._repository_name_in_namespace(item, namespace.name)
                if name:
                    names.append(name)
            elif isinstance(item, dict):
                name = item.get("RepoName") or item.get("Name")
                if name:
                    parsed_name = self._repository_name_in_namespace(
                        str(name),
                        namespace.name,
                    )
                    if parsed_name:
                        names.append(parsed_name)
        return names

    def list_tag_metadata(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
    ) -> list[ImageTagMetadata]:
        payload = self._call(
            namespace,
            "DescribeImagePersonal",
            {
                "RepoName": self._repo_name(repository),
                "Limit": TENCENT_PAGE_LIMIT,
                "Offset": 0,
            },
        )
        data = self._response_items(
            payload,
            "TagInfo",
            "ImageInfo",
            "ImageList",
            "Items",
        )
        return [
            self._tag_metadata(item)
            for item in data
            if isinstance(item, dict) and self._tag_name(item)
        ]

    def resolve_tag_digest(
        self,
        registry: ImageRegistry,
        namespace: ImageNamespace,
        repository: ImageRepository,
        tag: str,
    ) -> str:
        metadata = next(
            (
                item
                for item in self.list_tag_metadata(registry, namespace, repository)
                if item.tag == tag
            ),
            None,
        )
        digest = metadata.platforms[0].digest if metadata and metadata.platforms else ""
        if not digest:
            raise RegistryResponseError(f"image tag {tag} has no digest")
        return digest

    def _tag_metadata(self, item: dict) -> ImageTagMetadata:
        size = int(
            item.get("SizeByte") or item.get("Size") or item.get("ImageSize") or 0
        )
        created_at = self._parse_datetime(
            item.get("CreationTime") or item.get("CreatedAt")
        )
        updated_at = self._parse_datetime(
            item.get("PushTime") or item.get("UpdateTime") or item.get("UpdatedAt")
        )
        return ImageTagMetadata(
            tag=self._tag_name(item),
            platforms=[
                ImagePlatformMetadata(
                    digest=str(
                        item.get("TagId")
                        or item.get("Digest")
                        or item.get("ImageId")
                        or ""
                    ),
                    platform=self._platform(item),
                    size_bytes=size,
                    created_at=created_at,
                    updated_at=updated_at,
                )
            ],
        )

    @staticmethod
    def _repo_name(repository: ImageRepository) -> str:
        return f"{repository.namespace}/{repository.name}"

    @staticmethod
    def _repository_name_in_namespace(full_name: str, namespace: str) -> str | None:
        prefix = f"{namespace}/"
        if full_name.startswith(prefix):
            return full_name[len(prefix) :]
        if "/" not in full_name:
            return full_name
        return None

    @classmethod
    def _contains_repository(
        cls,
        items: list,
        repository: ImageRepository,
    ) -> bool:
        expected = cls._repo_name(repository)
        for item in items:
            if isinstance(item, str) and item == expected:
                return True
            if isinstance(item, dict):
                name = item.get("RepoName") or item.get("Name")
                if str(name or "") == expected:
                    return True
        return False

    @staticmethod
    def _platform(item: dict) -> str:
        os_name = str(item.get("OS") or "").strip()
        architecture = str(item.get("Architecture") or "").strip()
        if os_name and architecture:
            return f"{os_name}/{architecture}"
        return os_name or architecture or "-"

    @staticmethod
    def _tag_name(item: dict) -> str:
        return str(
            item.get("TagName") or item.get("Tag") or item.get("ImageVersion") or ""
        ).strip()

    @staticmethod
    def _parse_datetime(value) -> datetime | None:
        if not value:
            return None
        normalized = re.sub(
            r"([+-]\d{2}:?\d{2})\s+[A-Za-z]{2,5}$",
            r"\1",
            str(value).strip(),
        )
        try:
            parsed = datetime.fromisoformat(normalized.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)

    @staticmethod
    def _response_items(payload: dict, *keys: str) -> list:
        response = payload.get("Response") or {}
        data = response.get("Data") or []
        if isinstance(data, dict):
            for key in keys:
                if key in data:
                    data = data[key]
                    break
        elif not data:
            for key in keys:
                if key in response:
                    data = response[key]
                    break
        if not isinstance(data, list):
            raise RegistryResponseError("Tencent response must contain a list")
        return data

    def _call(self, namespace: ImageNamespace, action: str, payload: dict) -> dict:
        body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode(
            "utf-8"
        )
        timestamp = self._timestamp()
        request = Request(
            TENCENT_ENDPOINT,
            data=body,
            headers=self._headers(namespace, action, body, timestamp),
            method="POST",
        )
        try:
            with self._urlopen(request, timeout=self._timeout_seconds) as response:
                raw = response.read()
        except HTTPError as exc:
            self._raise_http_error(action, exc)
        except (URLError, TimeoutError, OSError) as exc:
            raise RegistryConnectionError(
                f"Tencent registry request failed for {action}"
            ) from exc

        try:
            result = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RegistryResponseError(
                f"invalid Tencent JSON response for {action}"
            ) from exc
        if not isinstance(result, dict):
            raise RegistryResponseError(f"Tencent response for {action} must be an object")
        error = (result.get("Response") or {}).get("Error")
        if error:
            self._raise_api_error(action, error)
        return result

    @staticmethod
    def _page_payload(**values) -> dict:
        return {
            **values,
            "Limit": TENCENT_PAGE_LIMIT,
            "Offset": 0,
        }

    def _headers(
        self,
        namespace: ImageNamespace,
        action: str,
        body: bytes,
        timestamp: int,
    ) -> dict[str, str]:
        date = datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%d")
        canonical_request = "\n".join(
            [
                "POST",
                "/",
                "",
                f"content-type:application/json; charset=utf-8\nhost:{TENCENT_HOST}\n",
                "content-type;host",
                hashlib.sha256(body).hexdigest(),
            ]
        )
        credential_scope = f"{date}/{TENCENT_SERVICE}/tc3_request"
        string_to_sign = "\n".join(
            [
                "TC3-HMAC-SHA256",
                str(timestamp),
                credential_scope,
                hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
            ]
        )
        signature = self._sign(namespace.api_client_secret, date, string_to_sign)
        authorization = (
            "TC3-HMAC-SHA256 "
            f"Credential={namespace.api_client_id}/{credential_scope}, "
            "SignedHeaders=content-type;host, "
            f"Signature={signature}"
        )
        return {
            "Authorization": authorization,
            "Content-Type": "application/json; charset=utf-8",
            "Host": TENCENT_HOST,
            "X-TC-Action": action,
            "X-TC-Region": TENCENT_REGION,
            "X-TC-Timestamp": str(timestamp),
            "X-TC-Version": TENCENT_VERSION,
        }

    @staticmethod
    def _sign(secret_key: str, date: str, string_to_sign: str) -> str:
        secret_date = hmac.new(
            ("TC3" + secret_key).encode("utf-8"),
            date.encode("utf-8"),
            hashlib.sha256,
        ).digest()
        secret_service = hmac.new(
            secret_date,
            TENCENT_SERVICE.encode("utf-8"),
            hashlib.sha256,
        ).digest()
        secret_signing = hmac.new(
            secret_service,
            b"tc3_request",
            hashlib.sha256,
        ).digest()
        return hmac.new(
            secret_signing,
            string_to_sign.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def _timestamp(self) -> int:
        if self._timestamp_func:
            return int(self._timestamp_func())
        return int(datetime.now(timezone.utc).timestamp())

    @staticmethod
    def _raise_http_error(action: str, exc: HTTPError) -> None:
        if exc.code in (401, 403):
            raise RegistryAuthenticationError(
                f"Tencent registry authentication failed for {action}: HTTP {exc.code}"
            ) from exc
        if exc.code == 404:
            raise RegistryRepositoryNotFoundError(
                f"Tencent registry resource not found for {action}: HTTP {exc.code}"
            ) from exc
        raise RegistryResponseError(
            f"Tencent registry request failed for {action}: HTTP {exc.code}"
        ) from exc

    @staticmethod
    def _raise_api_error(action: str, error: dict) -> None:
        code = str(error.get("Code") or "")
        message = str(error.get("Message") or code or "Tencent API error")
        if "AuthFailure" in code or "UnauthorizedOperation" in code:
            raise RegistryAuthenticationError(
                f"Tencent registry authentication failed for {action}: {message}"
            )
        if "NotFound" in code or "NotExist" in code or "NotExists" in code:
            raise RegistryRepositoryNotFoundError(
                f"Tencent registry resource not found for {action}: {message}"
            )
        raise RegistryResponseError(
            f"Tencent registry request failed for {action}: {message}"
        )
