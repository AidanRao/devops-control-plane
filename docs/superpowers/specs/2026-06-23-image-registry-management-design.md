# Image Registry Management Design

## Goal

Add a left navigation module named "镜像仓库" for managing container image registries. Services must select from configured repositories instead of accepting arbitrary image repository strings. The backend must be able to fetch tag metadata, including tag, size, created time, and platform, with Aliyun ACR supported first and a maintainable path for other Docker Registry v2 implementations.

## Terminology

The UI uses "镜像源" for a provider-level registry instance. A 镜像源 contains the registry host and provider-level credentials. Repositories are organized as:

1. 镜像源: `crpi-cayqrvwyllekrteg.cn-beijing.personal.cr.aliyuncs.com`
2. 命名空间: `personal_demos`
3. 仓库: `test-case-generate`

The full repository path is `crpi-cayqrvwyllekrteg.cn-beijing.personal.cr.aliyuncs.com/personal_demos/test-case-generate`.

## Backend Model

Add an image registry domain with these entities:

- `ImageRegistry`: provider-level registry instance. Fields include `id`, `name`, `registry_type`, `registry_url`, `username`, `password`, optional `auth_config`, and timestamps.
- `ImageNamespace`: namespace under a registry. Fields include `id`, `registry_id`, `name`, and timestamps.
- `ImageRepository`: repository under a namespace. Fields include `id`, `registry_id`, `namespace_id`, `name`, `full_name`, `last_synced_at`, and timestamps.
- `ImageTag`: synced tag metadata. Fields include `id`, `repository_id`, `tag`, `digest`, `size_bytes`, `created_at`, `platform`, and `synced_at`.

Services will store `image_repository_id` instead of user-entered `image_repository`. API service views may still include the resolved `image_repository` full path for display, but the repository ID is the source of truth.

Because this project does not use migrations and compatibility is not required for this change, the schema can be updated directly in `app/db/schema.py`.

## Registry Client Design

Add a small client abstraction:

```text
ImageRegistryClient
  list_tags(repository) -> list[str]
  inspect_tag(repository, tag) -> ImageTagMetadata
  list_tag_metadata(repository) -> list[ImageTagMetadata]
```

Implement `AliyunAcrRegistryClient` first. It will:

- Request an auth token from Aliyun Docker auth using provider-level username/password.
- Use Docker Registry v2 endpoints to list tags, fetch manifests, and fetch config blobs.
- Support Docker manifest v2, OCI image manifests, Docker manifest lists, and OCI indexes.
- For multi-architecture images, prefer `linux/amd64`, then `linux/arm64`, then the first valid platform.
- Calculate size from layer sizes and read created time from the config blob.

Provide a factory that chooses the client by `registry_type`. Start with `aliyun_acr` and keep `generic_registry` as a future extension point.

## API

Add REST endpoints:

- `GET /api/image-registries`
- `POST /api/image-registries`
- `GET /api/image-registries/{registry_id}`
- `PUT /api/image-registries/{registry_id}`
- `DELETE /api/image-registries/{registry_id}`
- `GET /api/image-registries/{registry_id}/namespaces`
- `POST /api/image-registries/{registry_id}/namespaces`
- `GET /api/image-repositories`
- `POST /api/image-repositories`
- `PUT /api/image-repositories/{repository_id}`
- `DELETE /api/image-repositories/{repository_id}`
- `POST /api/image-repositories/{repository_id}/sync-tags`
- `GET /api/image-repositories/{repository_id}/tags`

Repository creation accepts `registry_id`, `namespace`, and repository `name`. The service layer ensures namespace records are reused instead of duplicated.

## Service Import Rules

Service create/update payloads will use `image_repository_id`. The backend rejects missing or unknown repository IDs.

Docker Compose import parses the image reference, strips any tag or digest, and looks up the configured repository. If it is missing, parsing fails with a clear validation error so users must register the repository in "镜像仓库" first.

Deployments and image builds resolve the full image name through `image_repository_id` and append the requested tag. Tag validation continues to reject values containing `/` or `:`.

## Frontend

Add a left navigation item named "镜像仓库" that routes to a new `ImageRegistryList.vue` view.

The view includes:

- Registry management: create/edit/delete registry name, type, URL, username, and password.
- Repository management: create repositories by selecting a registry, entering namespace and repository name, and showing the full path.
- Tag table: show tag, size, created time, platform, and synced time.
- Sync action: trigger backend tag synchronization for a repository.

Service create/edit screens replace the free-form image repository input with a filterable repository select populated from configured repositories. Service detail screens keep showing the resolved full repository path.

## Error Handling

Validation errors return 422. Missing records return 404. Sync failures return 422 with a useful message for credential, permission, network, or manifest parsing failures. Passwords are accepted in create/update payloads, but read responses mask or omit the raw password.

## Testing

Backend tests cover:

- Image reference parsing into registry, namespace, and repository.
- Registry, namespace, repository, and tag persistence.
- Service create/update rejecting unknown repositories.
- Deployment and image build resolving the selected repository full path.
- Compose import rejecting images that are not registered.
- Aliyun ACR client parsing single-arch and multi-arch manifests into tag metadata.
- API CRUD and `sync-tags` behavior using a fake registry client.

Frontend verification uses `npm run build` after wiring the routes, API client, and views.
