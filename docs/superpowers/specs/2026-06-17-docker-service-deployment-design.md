# Docker Service Deployment MVP Design

## Context

The current control plane already has a useful operations foundation:

- FastAPI REST APIs and Vue management UI.
- Agent registration, heartbeat, resource metrics, and remarks.
- WebSocket-based command dispatch and result collection.
- Browser terminal sessions.
- SSO-protected UI and API routes.

The next step is to add a focused deployment capability without turning the first release into a full CI/CD platform. This MVP only supports single-machine Docker container replacement.

## Goals

- Manage projects and services in the control plane.
- Treat each service as one Docker container.
- Bind each service to one default Agent.
- Let users publish a service by entering only an image tag.
- Execute a destructive single-machine Docker container replacement.
- Always verify that the new container is running.
- Optionally verify an HTTP health check URL configured on the service.
- Store all project, service, deployment, step, and log state in memory for the MVP.
- Keep repository interfaces in place so future persistence can replace the in-memory implementation.

## Non-Goals

- No database or durable persistence in the MVP.
- No automatic rollback.
- No multi-machine rolling deployment.
- No blue-green deployment.
- No registry credential management; Agent machines are assumed to have Docker registry access already configured.
- No full image override during deployment; users provide only the tag.
- No Kubernetes support.
- No deployment approval workflow.

## Domain Model

### Project

A project is a business grouping. It owns one or more services.

Fields:

- `id`
- `name`
- `description`
- `created_at`
- `updated_at`

### Service

A service belongs to a project and maps to one Docker container on one default Agent.

Fields:

- `id`
- `project_id`
- `name`
- `default_agent_id`
- `container_name`
- `image_repository`
- `ports`
- `env`
- `volumes`
- `network`
- `restart_policy`
- `health_check_url`
- `health_check_timeout_seconds`
- `health_check_interval_seconds`
- `health_check_retries`
- `created_at`
- `updated_at`

`health_check_url` is optional. Container running checks are always required and cannot be disabled.

### Deployment

A deployment records one attempt to publish one service to its configured default Agent.

Fields:

- `id`
- `project_id`
- `service_id`
- `target_agent_id`
- `container_name`
- `image_tag`
- `resolved_image`
- `status`
- `steps`
- `created_at`
- `updated_at`
- `started_at`
- `finished_at`

`target_agent_id` and `container_name` are copied from the service at deployment creation time. This keeps historical deployment records accurate even if the service configuration changes later.

Deployment status values:

- `Pending`
- `Running`
- `Succeeded`
- `Failed`
- `Rejected`

### Deployment Step

A deployment step records one Docker or health-check phase.

Fields:

- `id`
- `deployment_id`
- `name`
- `status`
- `command`
- `stdout`
- `stderr`
- `started_at`
- `finished_at`
- `exit_code`

Step status values:

- `Pending`
- `Running`
- `Succeeded`
- `Failed`
- `Skipped`

## Image Resolution

Users only enter `image_tag` during deployment.

The backend resolves the full image as:

```text
service.image_repository + ":" + image_tag
```

Example:

```text
image_repository = chenxuanrao/devops-control-plane
image_tag = 202606171200
resolved_image = chenxuanrao/devops-control-plane:202606171200
```

## Deployment Flow

1. User opens a service detail page.
2. User enters an image tag and starts deployment.
3. Backend loads the service configuration.
4. Backend resolves the full Docker image.
5. Backend copies `default_agent_id` into `deployment.target_agent_id`.
6. Backend rejects the request if the same `target_agent_id + container_name` already has a running deployment.
7. Backend creates a deployment record and marks it `Running`.
8. Runner executes the Docker replacement steps on the target Agent.
9. Runner records each step status and command output.
10. Backend marks the deployment `Succeeded` or `Failed`.
11. Backend releases the deployment lock.

## Docker Replacement Steps

The first version uses destructive replacement and accepts service interruption.

Steps:

1. `docker pull <resolved_image>`
2. `docker inspect <container_name>` to record old container information if present.
3. `docker stop <container_name>` if the old container exists.
4. `docker rm <container_name>` if the old container exists.
5. `docker run` with service configuration and `<resolved_image>`.
6. `docker inspect` the new container and require state `running`.
7. If `health_check_url` is configured, run HTTP checks until success or retries are exhausted.

If any required step fails, the deployment is marked `Failed`. The system does not automatically restore the old container.

## Health Checks

Container running check:

- Always enabled.
- Implemented by inspecting the container state after `docker run`.
- Failure marks the deployment failed.

HTTP health check:

- Optional per service.
- Enabled only when `health_check_url` is non-empty.
- Uses the service health-check timeout, interval, and retry settings.
- Success requires a healthy HTTP response within the retry window.
- Failure marks the deployment failed.

## Concurrency

The system allows only one active deployment for the same:

```text
target_agent_id + container_name
```

If another deployment is already running for that pair, the new request is rejected with a clear message.

This prevents two deployments from racing on the same Docker container.

## Architecture

### API Layer

New REST resources:

- `GET /api/projects`
- `POST /api/projects`
- `GET /api/projects/{project_id}`
- `PUT /api/projects/{project_id}`
- `DELETE /api/projects/{project_id}`
- `GET /api/projects/{project_id}/services`
- `POST /api/projects/{project_id}/services`
- `GET /api/projects/{project_id}/services/{service_id}`
- `PUT /api/projects/{project_id}/services/{service_id}`
- `DELETE /api/projects/{project_id}/services/{service_id}`
- `POST /api/projects/{project_id}/services/{service_id}/deployments`
- `GET /api/projects/{project_id}/services/{service_id}/deployments`
- `GET /api/deployments/{deployment_id}`

### Service Layer

`ProjectService`:

- Validates and manages projects.

`ServiceService`:

- Validates and manages Docker service configuration.
- Ensures the configured default Agent exists or has been seen by the registry.

`DeploymentService`:

- Creates deployment records.
- Resolves images.
- Enforces deployment locks.
- Starts deployment execution.
- Updates final deployment status.

`DockerDeploymentRunner`:

- Converts service configuration into Docker commands.
- Executes steps through the existing Agent command channel.
- Records step output and status.

### Repository Layer

Repository protocols:

- `ProjectRepository`
- `ServiceRepository`
- `DeploymentRepository`

MVP implementations:

- `InMemoryProjectRepository`
- `InMemoryServiceRepository`
- `InMemoryDeploymentRepository`

Future implementations can replace these with SQLite or PostgreSQL-backed repositories without changing the API or service layer contracts.

## Frontend

MVP pages:

- Project list page.
- Project detail page with service list.
- Service detail page with:
  - service configuration,
  - publish form that only asks for image tag,
  - deployment history.
- Deployment detail page with:
  - deployment status,
  - resolved image,
  - target Agent,
  - step statuses,
  - stdout/stderr logs.

## Error Handling

- Missing project or service returns `404`.
- Unknown default Agent returns validation error when saving or deploying a service.
- Empty image tag is rejected.
- Image tags that look like full image references are rejected.
- Concurrent deployment for the same Agent and container is rejected.
- Offline Agent causes deployment creation to fail or the deployment to fail before Docker steps start.
- Docker command failures are recorded in the corresponding step.
- HTTP health-check failures are recorded as a failed health-check step.

## Testing Strategy

Backend tests:

- Project CRUD through service layer.
- Service CRUD and validation.
- Image tag resolution and full-image rejection.
- Deployment lock behavior.
- Successful deployment state transitions with a fake command executor.
- Failed Docker step marks deployment failed.
- Optional HTTP health check is skipped when no URL is configured.
- HTTP health-check failure marks deployment failed.

Frontend tests can be added later if the project introduces a frontend test runner. For the MVP, validate the UI through local build and manual browser verification.

## First Implementation Slice

The first slice should build the backend domain and APIs with in-memory repositories, then add a minimal UI for project, service, and deployment workflows.

Execution should reuse the existing Agent command channel first. A future version can introduce a dedicated Agent protocol event such as `docker.deploy` if the shell-command approach becomes hard to operate or audit.
