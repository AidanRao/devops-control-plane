# Image Registry Page Redesign

## Goal

Redesign image registry management around namespace-scoped credentials and a
two-level frontend:

1. A catalog page that displays every registry, namespace, and repository as
   an expandable hierarchy.
2. A repository detail page that displays associated services and
   multi-platform tag metadata.

Compatibility and data migration are out of scope. The database schema and API
contracts can change directly.

## Domain Model

### Image Registry

`ImageRegistry` represents a registry endpoint and contains:

- `id`
- `name`
- `registry_type`
- `registry_url`
- `auth_config`
- timestamps

Registry-level usernames and passwords are removed. A registry supports create
and update operations, but it cannot be deleted through the API or UI.

### Image Namespace

`ImageNamespace` represents a namespace within a registry and contains:

- `id`
- `registry_id`
- `name`
- `username`
- `password`
- timestamps

Every repository in the namespace shares this credential pair. Read responses
return the username and a `has_password` flag, but never return the raw
password.

Namespace names are unique within a registry. A namespace can be deleted only
when it has no repositories. The catalog UI hides the delete action for a
non-empty namespace, and the backend independently rejects the operation.

### Image Repository

`ImageRepository` represents a repository within a namespace and contains:

- `id`
- `namespace_id`
- `name`
- `last_synced_at`
- timestamps

The registry and full image path are derived through the namespace relation.
Repository names are unique within a namespace.

A repository cannot be deleted while one or more services reference it. The
backend returns the associated services in the conflict response so the UI can
explain what must be changed first.

## Persistence

Update `app/db/schema.py` directly:

- Remove `username` and `password` from `image_registries`.
- Add `username` and `password` to `image_namespaces`.
- Remove the redundant `registry_id` column from `image_repositories`.
- Change the repository uniqueness constraint to `(namespace_id, name)`.

No compatibility code, migration, or old-data conversion is required.

Repository queries join:

```text
image_repositories -> image_namespaces -> image_registries
```

This join supplies the registry ID, registry URL, namespace name, and full
repository path required by deployment and frontend consumers.

## Registry Client Authentication

Tag synchronization resolves authentication in this order:

1. Load the repository.
2. Load its namespace.
3. Load the namespace's registry.
4. Create the provider client from the registry type and provider
   configuration.
5. Authenticate requests with the namespace username and password.

The registry client interface receives the registry, namespace credentials,
and repository explicitly. It must not assume that authentication belongs to
the registry.

## API Design

### Registries

- `GET /api/image-registries`
- `POST /api/image-registries`
- `PUT /api/image-registries/{registry_id}`

The registry delete endpoint is removed.

### Namespaces

- `POST /api/image-namespaces`
- `PUT /api/image-namespaces/{namespace_id}`
- `DELETE /api/image-namespaces/{namespace_id}`

Namespace create and update payloads contain `registry_id`, `name`,
`username`, and `password`. An empty update password preserves the stored
password.

Deleting a namespace that contains repositories returns HTTP 409.

### Repositories

- `POST /api/image-repositories`
- `PUT /api/image-repositories/{repository_id}`
- `DELETE /api/image-repositories/{repository_id}`
- `GET /api/image-repositories/{repository_id}/tags`
- `POST /api/image-repositories/{repository_id}/sync-tags`

Repository create and update payloads contain `namespace_id` and `name`.
Repositories can select only an existing namespace.

Deleting a repository referenced by services returns HTTP 409 and identifies
the associated services. Other missing records return 404, while invalid or
duplicate values return 422.

### Catalog And Detail Reads

Add a catalog endpoint:

- `GET /api/image-registry-catalog`

It returns a nested structure:

```text
registry
  namespaces
    repositories
```

The catalog contains the identifiers, display fields, credential-presence
flag, and counts needed to render the hierarchy without client-side joining.

Add a repository detail endpoint:

- `GET /api/image-repositories/{repository_id}`

It returns:

- repository identity and full path
- parent namespace summary
- parent registry summary
- associated service summaries with project and service IDs

Tag data stays on the existing tag endpoint so it can be loaded and refreshed
independently from the repository detail.

## Catalog Page

Route: `/image-registries`

Use the approved expanded hierarchy layout:

```text
Registry
  Namespace
    Repository
```

Each level has contextual actions on its right side:

- Registry: edit, add namespace.
- Namespace: edit credentials, add repository, and delete only when empty.
- Repository: open detail, edit, delete.

The page-level action creates a registry. Repository creation requires
selecting an existing namespace; it never creates a namespace implicitly.

Registry groups and namespace groups are expandable. Repository names navigate
to the detail route. Empty states distinguish an empty catalog, an empty
registry, and an empty namespace.

## Repository Detail Page

Route: `/image-registries/repositories/:repositoryId`

The header contains:

- breadcrumb back to the catalog
- registry, namespace, and repository names
- full repository path
- synchronize-tags action

The content contains two responsive sections:

1. Associated services, with project context and links to service detail
   pages.
2. Tag metadata.

The tag table contains:

- Tag
- Platform
- Size
- Build time

Synchronization time is not displayed.

The frontend flattens each tag's platform list into adjacent rows. A pure
row-building helper records the row span for the first platform row. Element
Plus `span-method` merges the Tag cell across all platform rows belonging to
the same tag. Tags without platform entries render one fallback row.

If the repository does not exist, the page presents a clear not-found state
and a route back to the catalog.

## Error Handling

- Missing registry, namespace, repository, project, or service: HTTP 404.
- Invalid fields or duplicate names: HTTP 422.
- Deleting a non-empty namespace: HTTP 409 with a clear message.
- Deleting a repository referenced by services: HTTP 409 with associated
  service information.
- Registry authentication failure: HTTP 401.
- Registry connection or manifest inspection failure: HTTP 502.

Frontend mutations preserve the current catalog on failure and display the
backend detail message. Successful mutations reload the catalog. Successful
tag synchronization replaces only the tag table data.

## Testing

Backend tests cover:

- Namespace credentials are persisted and registry credentials no longer
  exist.
- Duplicate namespace and repository names are rejected.
- Repository creation requires an existing namespace.
- Repository full paths are derived through namespace and registry joins.
- A non-empty namespace cannot be deleted.
- A repository referenced by services cannot be deleted.
- The catalog endpoint returns the nested hierarchy.
- The repository detail endpoint returns associated services.
- API responses hide namespace passwords.
- Tag synchronization uses the namespace credentials.
- Existing deployment and build flows continue resolving repository paths by
  repository ID.

Frontend logic keeps hierarchy mapping and tag row-span construction in
focused TypeScript helpers. The frontend currently has no automated test
runner, so verification consists of TypeScript checking and a production
build, supplemented by backend tests for API contracts.

