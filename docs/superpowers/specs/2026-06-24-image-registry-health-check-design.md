# Image Registry Health Check Design

## Goal

Continuously verify image namespace credentials and repository existence while
keeping tag metadata synchronized.

The system checks all configured repositories every 10 minutes. Namespace and
repository records expose a simple healthy or unhealthy state. Creating or
editing a namespace or repository is allowed only after the proposed
configuration passes its remote check.

## Status Model

Add these fields to `image_namespaces` and `image_repositories`:

- `is_healthy`: non-null boolean
- `last_checked_at`: non-null timezone-aware timestamp

New records cannot be unchecked because remote validation is required before
they are persisted. Existing compatibility and data migration are out of
scope, so the schema can be changed directly.

The catalog API includes both fields for namespaces and repositories. The UI
shows no status column. Instead, the namespace and repository icons indicate
status:

- Healthy: use the current normal icon color.
- Unhealthy: use red.

Hovering the icon shows either `状态正常` or `状态异常`. Registry icons do not
represent health.

## Registry Client Checks

Extend the provider client with two explicit operations:

```text
check_namespace(registry, namespace)
check_repository(registry, namespace, repository)
```

### Namespace Check

The namespace check authenticates with the proposed namespace username and
password against the provider token endpoint. It does not depend on an
existing repository record.

For Aliyun ACR, request a token using the namespace scope accepted by the
provider. Receiving a valid token means the credentials are healthy.

### Repository Check

The repository check authenticates with the namespace credentials and calls
the repository tag-list endpoint.

- A valid tag-list response means the repository exists, including an empty
  tag list.
- HTTP 404 means the repository does not exist.
- HTTP 401 or 403 means authentication failed.
- Network and malformed-response errors are check failures.

Checks raise the existing typed registry client errors with clear messages so
API callers can explain the failure.

## Write-Before-Validation Rules

### Namespace Create

1. Validate and normalize local fields.
2. Construct an unsaved namespace candidate.
3. Load its registry and create the registry client.
4. Run `check_namespace` using the candidate credentials.
5. Persist only after the check succeeds, with `is_healthy=true` and
   `last_checked_at=now`.

If the check fails, no namespace record is created.

### Namespace Update

1. Load the current namespace.
2. Build a separate candidate object containing the proposed registry, name,
   username, and password. An empty password preserves the stored password.
3. Check the candidate credentials.
4. Copy the candidate values into the persisted object only after success.

If the check fails, the old namespace fields and health state remain
unchanged.

### Repository Create

1. Validate the selected namespace and repository name.
2. Construct an unsaved repository candidate with its derived registry URL and
   namespace fields.
3. Run `check_repository`.
4. Persist only after success, with healthy state and the current check time.

If the check fails, no repository record is created.

### Repository Update

Build and check an independent candidate using the proposed namespace and
repository name. Persist the new relation and name only after the check
succeeds. A failed check leaves the original repository unchanged.

## Tag Synchronization and Health Updates

Use one service operation for both manual and scheduled synchronization:

```text
sync_repository(repository_id)
```

It resolves the repository, namespace, registry, and provider client, then
fetches tag metadata.

On success:

- Replace stored tags atomically.
- Set repository health to true.
- Set repository `last_checked_at`.
- Set namespace health to true.
- Set namespace `last_checked_at`.

On authentication failure:

- Preserve existing tags.
- Mark both namespace and repository unhealthy.
- Update both check timestamps.
- Re-raise the authentication error.

On repository-not-found, connection, or response failure:

- Preserve existing tags.
- Mark the repository unhealthy.
- Update its check timestamp.
- Keep the namespace health unchanged unless the failure identifies invalid
  credentials.
- Re-raise the original error.

The existing manual `sync-tags` endpoint uses this operation, so manual
synchronization and scheduled checks share the same status behavior.

## Scheduled Synchronization

Add an `ImageRegistrySyncScheduler` with the same lifecycle pattern as the
existing container resource sampler.

Configuration:

- `IMAGE_REGISTRY_SYNC_INTERVAL_SECONDS`
- Default: `600`
- A value used by tests can be injected directly into the scheduler.

Lifecycle:

- Application startup starts the scheduler once.
- It immediately runs one synchronization cycle.
- It sleeps for the configured interval after each cycle.
- Application shutdown cancels and awaits the task.
- Repeated start calls do not create duplicate tasks.

Each cycle takes a fresh ordered snapshot of all repositories. Repository jobs
run with a conservative bounded concurrency limit. A failure for one
repository is caught and recorded by the shared synchronization operation,
then the cycle continues with the remaining repositories.

No scheduler dependency is added; use `asyncio` and `asyncio.to_thread` because
the existing registry HTTP client is synchronous.

## API

Existing registry and repository mutation endpoints keep their routes and
payloads. Their semantics change to remote validation before persistence.

API responses add:

```json
{
  "is_healthy": true,
  "last_checked_at": "2026-06-24T12:00:00Z"
}
```

Registry client errors retain their current HTTP mapping:

- Authentication failure: 401
- Connection or provider response failure: 502
- Missing remote repository: 422 with a clear repository-not-found message

Failed mutations do not close the frontend dialog because the request rejects.

## Frontend

The catalog keeps its current columns and does not add a status column.

Namespace and repository node icons receive a health class:

```text
healthy -> current normal color
unhealthy -> red background and red foreground
```

Each icon is wrapped in a tooltip:

- `状态正常`
- `状态异常`

Create and edit dialogs use their existing saving state while the backend runs
the remote check. On failure:

- Keep the dialog open.
- Keep the entered values.
- Show the backend error detail.

Successful operations reload the catalog and display the healthy icon.

## Error Isolation

- A scheduled failure never deletes or partially replaces tag metadata.
- One failing repository never stops the remaining scheduled jobs.
- Namespace authentication failures affect the namespace and the repository
  that exposed the failure.
- Repository-specific failures do not overwrite the namespace health state.
- Candidate checks never mutate persisted records before success.

## Testing

Backend tests cover:

- Namespace create and update require successful credential checks.
- Failed namespace checks leave persistence unchanged.
- Repository create and update require a successful existence check.
- Empty remote tag lists still count as an existing repository.
- Failed repository checks leave persistence unchanged.
- Successful synchronization updates tags and both health records.
- Authentication failure marks namespace and repository unhealthy.
- Repository-not-found and connection failures mark only the repository
  unhealthy.
- Failed synchronization preserves previous tags.
- Scheduler runs immediately, isolates repository failures, starts once, and
  stops cleanly.
- Catalog and detail APIs serialize health fields.

Frontend verification covers:

- Namespace and repository icons use healthy and unhealthy classes.
- Tooltips show the simple normal or abnormal text.
- No status column or status filter is introduced.
- Production TypeScript checking and Vite build succeed.
