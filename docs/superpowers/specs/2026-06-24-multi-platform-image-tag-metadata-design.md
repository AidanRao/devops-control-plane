# Multi-Platform Image Tag Metadata Design

## Goal

Store and display independent size and build-time metadata for every platform
published under an image tag.

## Data Model

Keep one `image_tags` row per repository and tag. Replace the scalar digest,
size, build time, and platform columns with a JSON `platforms` column.

Each JSON item has this shape:

```json
{
  "digest": "sha256:...",
  "platform": "linux/arm/v7",
  "size_bytes": 60114944,
  "created_at": "2026-06-23T10:02:00+00:00"
}
```

The `(repository_id, tag)` natural key remains unchanged. Platform names use
`os/architecture` and append `/variant` when supplied by the registry.

No compatibility or data migration is required. Existing scalar metadata
columns can be removed directly.

## Registry Inspection

`DockerManifestInspector` returns one tag metadata object containing a list of
platform metadata:

- A manifest list or OCI index is filtered to entries whose OS,
  architecture, and digest are present and not `unknown`.
- Every valid child manifest is fetched.
- Layer sizes are summed separately for each child manifest.
- The config blob build time is fetched separately for each platform.
- A single-image manifest produces one platform item. If its platform cannot
  be inferred, its platform label is `-`.
- Platform entries preserve registry order and include variants such as
  `linux/arm/v7`.

If any child manifest or config blob fails, the tag inspection fails. A failed
sync must not replace previously stored metadata with a partial result.

## Concurrency

Use the Python standard library `ThreadPoolExecutor`; no new dependency is
needed.

- Tags are inspected concurrently.
- Child manifests within a tag are inspected concurrently.
- Both levels share a conservative configured worker limit, defaulting to 8.
- Returned tag order follows the registry tag list rather than task completion
  order.

The HTTP client remains synchronous and isolated behind the existing registry
client interface.

## API And UI

The tag API returns:

```json
{
  "tag": "v1.0.0",
  "platforms": [
    {
      "digest": "sha256:...",
      "platform": "linux/amd64",
      "size_bytes": 61561958,
      "created_at": "2026-06-23T10:00:00+00:00"
    }
  ]
}
```

The frontend flattens the platform array for display. Each table row represents
one `tag + platform` and shows that platform's own size and build time. Tags
with no platform entries show one fallback row using `-`.

## Testing

Tests cover:

- Multiple platforms under one tag.
- Platform variants.
- Independent size and build time values.
- Single-manifest fallback.
- JSON persistence and reload.
- Stable output ordering under concurrent inspection.
- Failure of one platform leaving old synchronized data untouched.
- API serialization and frontend production build.
