# Manual Image Build Design

## Goal

Support manually triggered image builds for a service. A service can store build settings. When a user starts a build, they choose a Git branch and image tag. The selected agent pulls the repository, builds the image from the configured work directory, and pushes the image to the configured registry. Building does not deploy the image.

## Scope

In scope:

- Add build configuration to service create and edit.
- Let users manually trigger a build from the service detail page.
- Require the user to provide a Git branch and image tag for each build.
- Execute build steps on the selected build agent.
- Persist build history and per-step command output.

Out of scope:

- Automatic build on service creation.
- Automatic deployment after build.
- Remote branch discovery.
- Build arguments, custom Dockerfile path, cancellation, and scheduled builds.

## Data Model

Extend `DockerService` and the `services` table with:

- `build_enabled: bool`
- `build_agent_id: str`
- `git_repository: str`
- `build_context_dir: str`

`image_repository` remains the target image repository and is shared by deployment and build.

Add `image_builds`:

- `id`
- `project_id`
- `service_id`
- `agent_id`
- `git_repository`
- `git_branch`
- `build_context_dir`
- `image_tag`
- `resolved_image`
- `status`
- `created_at`
- `updated_at`
- `started_at`
- `finished_at`

Add `image_build_steps` with the same shape as deployment steps:

- `id`
- `build_id`
- `name`
- `status`
- `command`
- `stdout`
- `stderr`
- `started_at`
- `finished_at`
- `exit_code`

## Backend API

Extend service payload and view schemas with the build configuration fields.

Add endpoints:

- `POST /api/projects/{project_id}/services/{service_id}/image-builds`
- `GET /api/projects/{project_id}/services/{service_id}/image-builds`
- `GET /api/image-builds/{build_id}`

Create request:

- `git_branch`
- `image_tag`

The API validates that:

- The project and service exist.
- Build is enabled.
- `build_agent_id`, `git_repository`, `build_context_dir`, `image_repository`, `git_branch`, and `image_tag` are present.
- The build agent exists and is online.
- `image_tag` does not include `/` or `:`.
- No active build is already running for the same agent and service.

## Build Runner

The build runner executes command steps through the existing agent command executor and records each step.

The working path on the agent is:

```text
~/.devops-control-plane/builds/<service_id>
```

Steps:

1. Prepare workspace.
2. Clone repository if missing, otherwise fetch.
3. Checkout requested branch.
4. Pull latest branch with fast-forward only.
5. Build image with `docker build -t <resolved_image> <build_context_dir>`.
6. Push image with `docker push <resolved_image>`.

Commands must quote user-controlled values with `shlex.quote`.

Status behavior:

- Any failed step marks the build `Failed`.
- All successful steps mark the build `Succeeded`.
- Build completion updates `finished_at` and `updated_at`.

## Frontend

Service create/edit dialog adds a build section:

- Toggle for enabling manual image builds.
- Build agent selector.
- Git repository input.
- Build work directory input, default `.`.

Service detail adds an image build panel:

- Branch input.
- Tag input.
- Resolved image preview.
- Trigger button.
- Build history table with status, branch, tag, image, agent, and time.

Build detail view should reuse the deployment detail style where practical and show step commands and outputs.

## Testing

Backend tests:

- Service creation persists build config.
- Build creation requires enabled config and online build agent.
- Build rejects full image references as tags.
- Successful build records all Git, Docker build, and Docker push steps.
- Failed build marks the build failed and stops later steps.
- Repository persistence round-trips build records and steps.

Frontend verification:

- TypeScript build passes.
- Service dialog includes build fields in create and edit payloads.
- Service detail can trigger a build and render build history.
