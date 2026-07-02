# Tencent TCR Personal Registry Design

## Goal

Add Tencent Cloud personal edition container registry support while keeping the
current image registry workspace usable for Aliyun ACR.

Tencent personal repositories must use Tencent Cloud's official TCR OpenAPI for
namespace, repository, and tag operations. Aliyun ACR keeps Docker Registry v2
tag synchronization, but namespace and repository checks are no longer treated
as reliable remote validation.

## Provider Model

Add `tencent_tcr_personal` as a registry type.

The existing `ImageRegistry`, `ImageNamespace`, and `ImageRepository` tables are
kept. Tencent namespace credentials reuse the existing namespace fields:

- `username`: Tencent `clientId`
- `password`: Tencent `clientSecret`

The frontend labels these fields according to the selected registry type. For
Aliyun ACR they remain username and password. For Tencent TCR personal they are
client ID and client secret.

Tencent OpenAPI region is fixed to `ap-guangzhou`.

## Provider Client Interface

Extend the registry client abstraction so provider-specific behavior is explicit:

```text
check_namespace(registry, namespace) -> None
check_repository(registry, namespace, repository) -> None
list_tag_metadata(registry, namespace, repository) -> list[ImageTagMetadata]
create_remote_repository(registry, namespace, repository) -> None
delete_remote_repository(registry, namespace, repository) -> None
list_remote_repositories(registry, namespace) -> list[str]
```

Provider clients may raise `NotImplementedError` for unsupported remote
mutation operations. The service layer maps unsupported operations to a 422
response with a clear message.

## Aliyun ACR Behavior

Aliyun ACR keeps only the tag synchronization behavior that is known to work:

- `list_tag_metadata` continues to use Docker Registry v2 `/tags/list`,
  manifests, and blobs.
- `check_namespace` becomes a no-op.
- `check_repository` becomes a no-op.
- `create_remote_repository`, `delete_remote_repository`, and
  `list_remote_repositories` are unsupported.

Aliyun create and edit flows therefore persist local namespace and repository
records without remote validation. Their health is displayed as unknown until a
tag sync succeeds. A successful tag sync marks the repository and namespace as
healthy. A failed Aliyun tag sync does not prove that the repository is broken,
because an empty remote repository can also fail to produce tags.

## Tencent TCR Personal Behavior

Implement `TencentTcrPersonalRegistryClient` using Tencent Cloud API 3.0
requests to `tcr.tencentcloudapi.com`.

Supported actions:

- `DescribeNamespacePersonal`: verify namespace information.
- `DescribeRepositoryOwnerPersonal`: verify whether a repository exists.
- `CreateRepositoryPersonal`: create a missing remote repository after explicit
  user confirmation.
- `DeleteRepositoryPersonal`: delete a remote repository only after explicit
  high-risk confirmation.
- `DescribeImagePersonal`: list tags for a repository.

OpenAPI credentials come from namespace `clientId` and `clientSecret`.
Requests use TC3-HMAC-SHA256 signing in the backend with standard-library
`hashlib`, `hmac`, `json`, and `urllib`.

Tencent tag metadata is built from the `DescribeImagePersonal` response. If
Tencent returns tag size or created time fields, map them into
`ImageTagMetadata` and `ImagePlatformMetadata`. If platform-level details are
not available from the API response, store one platform entry with platform
`-`, size if present, and created time if present.

## Repository Create Flow

For Tencent registries, the frontend uses a two-step create flow:

1. User enters namespace and repository name.
2. Frontend calls a backend remote-check endpoint.
3. If the remote repository exists, frontend creates the local record.
4. If the remote repository is missing, frontend shows a confirmation dialog:
   "远端仓库不存在，是否在腾讯云创建？"
5. If the user confirms, frontend calls a backend remote-create endpoint, then
   creates the local record.
6. If the user cancels, no local record is created.

For Aliyun registries, local repository creation does not perform remote
validation and does not offer remote creation.

## Repository Delete Flow

Deleting a repository always asks for local deletion confirmation.

For Tencent registries the dialog also offers an explicit high-risk option:

```text
同时删除腾讯云远端仓库及其中镜像数据
```

If selected, the dialog warns that the remote operation is irreversible. The
frontend calls the remote-delete endpoint before deleting the local record. If
remote deletion fails, the local record remains so the user can retry or choose
local-only deletion.

For Aliyun registries, deleting a repository removes only the local record.

## Namespace Repository Sync

The namespace table shows a "同步远端仓库" action for Tencent registries.

The backend endpoint calls `list_remote_repositories` for that namespace and
creates local repository records for remote repositories that are not already
registered. Existing local records are left unchanged. The response includes
created repository records and counts so the frontend can show a concise result.

This operation does not delete local records that no longer exist remotely.
Removal remains explicit through the repository delete flow.

## API Changes

Add REST endpoints:

- `POST /api/image-repositories/check-remote`
  - body: `{ "namespace_id": "...", "name": "..." }`
  - response: `{ "exists": true | false }`
- `POST /api/image-repositories/create-remote`
  - body: `{ "namespace_id": "...", "name": "..." }`
  - creates a Tencent remote repository.
- `POST /api/image-repositories/{repository_id}/delete-remote`
  - deletes a Tencent remote repository.
- `POST /api/image-namespaces/{namespace_id}/sync-repositories`
  - imports missing Tencent repositories under the namespace.

Existing create, update, delete, list, and tag sync endpoints remain available.

## Health Display

The API adds derived `health_status` fields to namespace and repository views:

- `ok`: remote state or tag sync succeeded.
- `error`: the system has a reliable failure signal.
- `unknown`: the provider cannot reliably prove the state.

Existing `is_healthy` remains for storage compatibility. Frontend status badges
use `health_status` and keep `is_healthy` only for compatibility.

Initial Aliyun namespace and repository records display as unknown. Aliyun
repositories display ok after a successful tag sync. Tencent repositories display
ok after a successful remote check, remote creation, or tag sync. Tencent
authentication and repository-not-found failures display error.

## Frontend Changes

Registry form:

- Add "腾讯云 TCR 个人版" registry type.
- For Tencent, registry URL placeholder uses Tencent personal registry
  host format, while the OpenAPI region stays fixed to `ap-guangzhou`.

Namespace form:

- For Aliyun: labels are username and password.
- For Tencent: labels are client ID and client secret.

Repository table:

- Status badge supports normal, abnormal, and unknown.
- Tencent delete dialog includes the high-risk remote deletion option.

Namespace table:

- Tencent rows show "同步远端仓库".
- Clicking it imports missing repositories and refreshes the catalog.

## Error Handling

Tencent OpenAPI errors are mapped as follows:

- Authentication and authorization errors -> `RegistryAuthenticationError`.
- Missing namespace or repository -> `RegistryRepositoryNotFoundError`.
- Network, timeout, invalid JSON, and malformed response -> typed registry
  client errors with sanitized messages.

Error messages must not include client secrets, request signatures, or query
parameters containing sensitive data.

## Testing

Backend tests cover:

- Tencent request signing sends expected action, region, and JSON body.
- Tencent namespace check maps API success and failure.
- Tencent repository check distinguishes existing and missing repositories.
- Tencent remote create and delete call the expected OpenAPI actions.
- Tencent tag listing maps `DescribeImagePersonal` data into stored tag
  metadata.
- Aliyun namespace and repository checks are no-ops.
- Aliyun successful tag sync marks health ok; failed tag sync does not turn an
  unknown Aliyun repository into a reliable error.
- Namespace repository sync imports missing Tencent repositories and preserves
  existing local records.
- API endpoints return expected success and error payloads.

Frontend tests or build verification cover:

- Registry type labels.
- Tencent credential labels.
- Tencent create flow with missing remote repository confirmation.
- Tencent delete flow with high-risk remote deletion option.
- Unknown health status rendering.

## References

- Tencent Cloud API Explorer: `CreateRepositoryPersonal`
- Tencent Cloud API Explorer: `DeleteRepositoryPersonal`
- Tencent Cloud API Explorer: `DescribeImagePersonal`
- Tencent Cloud API Explorer: `DescribeNamespacePersonal`
- Tencent Cloud API Explorer: `DescribeRepositoryOwnerPersonal`
