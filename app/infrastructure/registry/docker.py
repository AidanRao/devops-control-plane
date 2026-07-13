from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Callable

from ...modules.image_registries.domain import ImagePlatformMetadata, ImageTagMetadata
from .base import RegistryResponseError


ACCEPT_MANIFESTS = ", ".join(
    [
        "application/vnd.docker.distribution.manifest.v2+json",
        "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
        "application/vnd.oci.image.index.v1+json",
    ]
)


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
        size_bytes = sum(
            int(layer.get("size") or 0) for layer in manifest.get("layers") or []
        )
        created_at = None
        if config_digest:
            created = self._fetch_blob(config_digest).get("created")
            if created:
                try:
                    created_at = datetime.fromisoformat(
                        str(created).replace("Z", "+00:00")
                    )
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
            and (item.get("platform") or {}).get("architecture")
            not in (None, "unknown")
            and item.get("digest")
        ]

    @staticmethod
    def _platform_name(platform: dict) -> str:
        parts = [str(platform["os"]), str(platform["architecture"])]
        if platform.get("variant"):
            parts.append(str(platform["variant"]))
        return "/".join(parts)
