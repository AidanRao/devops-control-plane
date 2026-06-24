# Multi-Platform Image Tag Metadata Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Store every platform published by an image tag with its own digest, size, and build time, then display each platform as a separate table row.

**Architecture:** Keep one database row per repository and tag, with a JSON `platforms` array containing platform-specific metadata. Refactor manifest inspection into single-manifest inspection plus multi-platform orchestration, and use bounded standard-library thread pools for concurrent tag and child-manifest fetching while preserving deterministic output order.

**Tech Stack:** Python 3.11, dataclasses, SQLAlchemy Core JSON columns, `concurrent.futures.ThreadPoolExecutor`, FastAPI/Pydantic, Vue 3, TypeScript, Element Plus, unittest.

---

## File Structure

- Modify `app/image_registries/domain.py`: introduce `ImagePlatformMetadata` and replace scalar tag metadata fields with `platforms`.
- Modify `app/db/schema.py`: replace scalar image tag metadata columns with a JSON column.
- Modify `app/image_registries/repositories.py`: serialize and deserialize platform JSON atomically.
- Modify `app/image_registries/clients.py`: inspect every valid platform and add bounded concurrency.
- Modify `app/schemas/rest.py` and `app/api/routes.py`: expose nested platform metadata.
- Modify `frontend/src/api/imageRegistries.ts`: update API types.
- Modify `frontend/src/views/ImageRegistryList.vue`: flatten nested platforms into one row per tag and platform.
- Modify `tests/test_image_registries.py`: cover parsing, persistence, concurrency order, failure atomicity, and API mapping.

## Task 1: Domain Model and JSON Persistence

**Files:**
- Modify: `app/image_registries/domain.py`
- Modify: `app/db/schema.py`
- Modify: `app/image_registries/repositories.py`
- Test: `tests/test_image_registries.py`

- [ ] **Step 1: Write failing persistence tests**

Add imports and a test using distinct platform sizes and timestamps:

```python
from app.image_registries.domain import ImagePlatformMetadata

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
```

- [ ] **Step 2: Run the persistence test to verify failure**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_image_registries.ImageRegistryRepositoryTests.test_replaces_and_reloads_tag_platform_metadata -v
```

Expected: FAIL because `ImagePlatformMetadata` and `platforms` do not exist.

- [ ] **Step 3: Replace scalar domain fields with platform metadata**

Use:

```python
@dataclass
class ImagePlatformMetadata:
    digest: str = ""
    platform: str = "-"
    size_bytes: int = 0
    created_at: Optional[datetime] = None


@dataclass
class ImageTag:
    id: str
    repository_id: str
    tag: str
    platforms: list[ImagePlatformMetadata] = field(default_factory=list)
    synced_at: datetime = field(default_factory=utcnow)


@dataclass
class ImageTagMetadata:
    tag: str
    platforms: list[ImagePlatformMetadata] = field(default_factory=list)
```

Export `ImagePlatformMetadata` from `app/image_registries/__init__.py`.

- [ ] **Step 4: Replace image tag scalar columns with JSON**

In `app/db/schema.py`, define:

```python
image_tags = Table(
    "image_tags",
    metadata,
    Column("id", String(64), primary_key=True),
    Column(
        "repository_id",
        String(64),
        ForeignKey("image_repositories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("tag", String(300), nullable=False),
    Column("platforms", JSON, nullable=False, default=list),
    Column("synced_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("repository_id", "tag"),
)
```

- [ ] **Step 5: Add repository JSON mapping**

Serialize timestamps to ISO strings:

```python
def _platform_value(item: ImagePlatformMetadata) -> dict[str, object]:
    return {
        "digest": item.digest,
        "platform": item.platform,
        "size_bytes": item.size_bytes,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    }


def _platform(item: dict[str, object]) -> ImagePlatformMetadata:
    created = item.get("created_at")
    return ImagePlatformMetadata(
        digest=str(item.get("digest") or ""),
        platform=str(item.get("platform") or "-"),
        size_bytes=int(item.get("size_bytes") or 0),
        created_at=datetime.fromisoformat(str(created)) if created else None,
    )
```

`replace_tags()` inserts `platforms=[_platform_value(item) ...]`; `_tag()` returns `platforms=[_platform(item) ...]`. Keep the existing transaction boundary so replacement is atomic.

- [ ] **Step 6: Run repository and module tests**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_image_registries.ImageRegistryRepositoryTests -v
```

Then:

```bash
conda run -n devops-control-plane python -m unittest tests.test_image_registries -v
```

Expected: PASS after updating existing fixtures to construct `platforms`.

- [ ] **Step 7: Commit**

```bash
git add app/image_registries/domain.py app/image_registries/__init__.py \
  app/db/schema.py app/image_registries/repositories.py tests/test_image_registries.py
git commit -m "feat: persist multi-platform image tag metadata"
```

## Task 2: Inspect Every Platform and Preserve Platform Details

**Files:**
- Modify: `app/image_registries/clients.py`
- Test: `tests/test_image_registries.py`

- [ ] **Step 1: Write a failing multi-platform inspection test**

Replace the current preferred-platform test with:

```python
def test_extracts_every_valid_platform_with_variant(self) -> None:
    manifests = {
        "v1.0.0": {
            "mediaType": "application/vnd.oci.image.index.v1+json",
            "manifests": [
                {
                    "digest": "sha256:amd",
                    "platform": {"os": "linux", "architecture": "amd64"},
                },
                {
                    "digest": "sha256:arm",
                    "platform": {"os": "linux", "architecture": "arm64"},
                },
                {
                    "digest": "sha256:armv7",
                    "platform": {
                        "os": "linux",
                        "architecture": "arm",
                        "variant": "v7",
                    },
                },
                {
                    "digest": "sha256:unknown",
                    "platform": {"os": "unknown", "architecture": "unknown"},
                },
            ],
        },
        "sha256:amd": {
            "config": {"digest": "sha256:config-amd"},
            "layers": [{"size": 100}],
        },
        "sha256:arm": {
            "config": {"digest": "sha256:config-arm"},
            "layers": [{"size": 80}],
        },
        "sha256:armv7": {
            "config": {"digest": "sha256:config-armv7"},
            "layers": [{"size": 70}],
        },
    }
    configs = {
        "sha256:config-amd": {"created": "2026-06-23T10:00:00Z"},
        "sha256:config-arm": {"created": "2026-06-23T10:01:00Z"},
        "sha256:config-armv7": {"created": "2026-06-23T10:02:00Z"},
    }
    metadata = DockerManifestInspector(
        fetch_manifest=manifests.__getitem__,
        fetch_blob=configs.__getitem__,
    ).inspect("v1.0.0")

    self.assertEqual(
        [(item.platform, item.size_bytes) for item in metadata.platforms],
        [
            ("linux/amd64", 100),
            ("linux/arm64", 80),
            ("linux/arm/v7", 70),
        ],
    )
```

- [ ] **Step 2: Run the inspector test to verify failure**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_image_registries.DockerManifestInspectorTests.test_extracts_every_valid_platform_with_variant -v
```

Expected: FAIL because the inspector returns only one platform.

- [ ] **Step 3: Split single-manifest inspection from index traversal**

Implement:

```python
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
    platforms = [
        self._inspect_manifest(
            self._fetch_manifest(item["digest"]),
            tag,
            self._platform_name(item["platform"]),
        )
        for item in candidates
    ]
    return ImageTagMetadata(tag=tag, platforms=platforms)
```

Helper behavior:

```python
def _platform_name(self, platform: dict) -> str:
    parts = [str(platform["os"]), str(platform["architecture"])]
    if platform.get("variant"):
        parts.append(str(platform["variant"]))
    return "/".join(parts)
```

`_inspect_manifest()` returns `ImagePlatformMetadata`, using the manifest config digest, layer sum, and config build time.

- [ ] **Step 4: Run inspector and client tests**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_image_registries.DockerManifestInspectorTests \
  tests.test_image_registries.AliyunAcrRegistryClientTests -v
```

Expected: PASS after existing client assertions use `tags[0].platforms[0]`.

- [ ] **Step 5: Commit**

```bash
git add app/image_registries/clients.py tests/test_image_registries.py
git commit -m "feat: inspect every image platform"
```

## Task 3: Add Bounded Concurrent Synchronization

**Files:**
- Modify: `app/image_registries/clients.py`
- Test: `tests/test_image_registries.py`

- [ ] **Step 1: Write failing stable-order concurrency tests**

Use events to make tasks finish in reverse order while asserting registry order:

```python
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
```

Add an inspector test where child manifests finish in reverse order but the result follows manifest-index order.

- [ ] **Step 2: Run concurrency tests to verify failure**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_image_registries.AliyunAcrRegistryClientTests.test_concurrent_tag_inspection_preserves_registry_order -v
```

Expected: FAIL because no concurrent inspection helper exists.

- [ ] **Step 3: Add configurable thread pools**

Use:

```python
from concurrent.futures import ThreadPoolExecutor

class DockerManifestInspector:
    def __init__(self, fetch_manifest, fetch_blob, max_workers: int = 8) -> None:
        self._fetch_manifest = fetch_manifest
        self._fetch_blob = fetch_blob
        self._max_workers = max(1, max_workers)

    def _inspect_index(self, tag: str, candidates: list[dict]) -> list[ImagePlatformMetadata]:
        with ThreadPoolExecutor(
            max_workers=min(self._max_workers, len(candidates))
        ) as executor:
            return list(executor.map(lambda item: self._inspect_candidate(tag, item), candidates))
```

For tag-level concurrency:

```python
class AliyunAcrRegistryClient:
    def __init__(self, urlopen_func=urlopen, timeout_seconds=30, max_workers=8) -> None:
        self._urlopen = urlopen_func
        self._timeout_seconds = timeout_seconds
        self._max_workers = max(1, max_workers)

    def _inspect_tags(self, tags, inspector):
        if not tags:
            return []
        with ThreadPoolExecutor(
            max_workers=min(self._max_workers, len(tags))
        ) as executor:
            return list(executor.map(inspector.inspect, tags))
```

`executor.map()` preserves input order and propagates a worker exception before the repository replacement is called.

- [ ] **Step 4: Test failure atomicity**

Add a service test:

```python
def test_failed_sync_preserves_existing_tag_metadata(self) -> None:
    repository = self.service.create_repository(
        self.registry.id,
        "personal_demos",
        "api",
    )
    existing = ImageTagMetadata(
        tag="stable",
        platforms=[ImagePlatformMetadata(platform="linux/amd64", size_bytes=10)],
    )
    self.repository.replace_tags(repository.id, [existing])
    self.service.client_factory = lambda registry: FailingRegistryClient()

    with self.assertRaisesRegex(RegistryResponseError, "child failed"):
        self.service.sync_tags(repository.id)

    self.assertEqual(self.service.list_tags(repository.id)[0].platforms[0].size_bytes, 10)
```

- [ ] **Step 5: Run all image registry tests**

Run:

```bash
conda run -n devops-control-plane python -m unittest tests.test_image_registries -v
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add app/image_registries/clients.py tests/test_image_registries.py
git commit -m "perf: fetch image platform metadata concurrently"
```

## Task 4: API Contract and Platform-Row UI

**Files:**
- Modify: `app/schemas/rest.py`
- Modify: `app/api/routes.py`
- Modify: `frontend/src/api/imageRegistries.ts`
- Modify: `frontend/src/views/ImageRegistryList.vue`
- Test: `tests/test_image_registries.py`

- [ ] **Step 1: Write a failing API mapping test**

Add:

```python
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
```

- [ ] **Step 2: Run the API test to verify failure**

Run:

```bash
conda run -n devops-control-plane python -m unittest \
  tests.test_image_registries.ImageRegistryApiTests.test_image_tag_view_keeps_platform_specific_metadata -v
```

Expected: FAIL because `ImageTagView` still exposes scalar fields.

- [ ] **Step 3: Add nested API schemas**

Use:

```python
class ImagePlatformView(BaseModel):
    digest: str = ""
    platform: str = "-"
    size_bytes: int = 0
    created_at: Optional[datetime] = None


class ImageTagView(BaseModel):
    id: str
    repository_id: str
    tag: str
    platforms: List[ImagePlatformView] = Field(default_factory=list)
    synced_at: datetime
```

Map every domain platform in `_image_tag_view()`.

- [ ] **Step 4: Update frontend types and flatten rows**

Define:

```typescript
export interface ImagePlatform {
  digest: string
  platform: string
  size_bytes: number
  created_at?: string | null
}

export interface ImageTag {
  id: string
  repository_id: string
  tag: string
  platforms: ImagePlatform[]
  synced_at: string
}
```

In `ImageRegistryList.vue`:

```typescript
const tagRows = computed(() =>
  tags.value.flatMap(tag => {
    const platforms = tag.platforms.length
      ? tag.platforms
      : [{ digest: '', platform: '-', size_bytes: 0, created_at: null }]
    return platforms.map(platform => ({
      key: `${tag.id}:${platform.platform}:${platform.digest}`,
      tag: tag.tag,
      synced_at: tag.synced_at,
      ...platform,
    }))
  }),
)
```

Bind the table to `tagRows`, use `row.created_at` for build time, and keep each platform's own `size_bytes`.

- [ ] **Step 5: Run backend tests and frontend build**

Run:

```bash
conda run -n devops-control-plane python -m unittest discover tests -v
```

Expected: PASS.

Run:

```bash
cd frontend
npm run build
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add app/schemas/rest.py app/api/routes.py tests/test_image_registries.py \
  frontend/src/api/imageRegistries.ts frontend/src/views/ImageRegistryList.vue
git commit -m "feat: display image tag metadata by platform"
```

## Task 5: Final Verification

**Files:**
- Verify all modified files.

- [ ] **Step 1: Run the full backend suite**

```bash
conda run -n devops-control-plane python -m unittest discover tests -v
```

Expected: all tests PASS.

- [ ] **Step 2: Run the frontend production build**

```bash
cd frontend
npm run build
```

Expected: build succeeds.

- [ ] **Step 3: Verify the management page**

Start the backend and inspect `/ui/image-registries` at desktop and 390px widths. Verify:

- One row appears for every `tag + platform`.
- Variant labels such as `linux/arm/v7` are not truncated.
- Each row shows its own size and build time.
- The table has no horizontal page overflow or overlapping controls.

- [ ] **Step 4: Review schema assumptions**

Confirm that no migration or compatibility code was added and document that an existing development database must be recreated because `image_tags` changes shape.

