# Docker Network Support Design

## Goal

Add first-class Docker network support for project deployments.

Users can create Docker networks inside a project, then select one network for each
service. During deployment, the platform ensures the selected Docker network exists
on the target Agent before starting the container.

The first version supports local Docker `bridge` networks only. Services that need
to communicate through the same project network must be deployed to the same Agent.

## Non-Goals

- No Docker Compose import changes in this feature.
- No cross-Agent or multi-host networking.
- No Docker overlay, macvlan, host, none, or custom driver support.
- No multi-network service attachment.
- No static IP, subnet, gateway, IPAM, IPv6, DNS, extra hosts, or network aliases.
- No compatibility requirement for the existing free-text service `network` field.
  The implementation may replace it with the new project network model and remove
  obsolete code paths.

## User Model

A project owns a list of Docker networks.

Example:

```text
Project: Joinup
Network display name: Joinup
Docker network name: joinup
Driver: bridge
```

Each service may select one project network or choose no project network. If a
service selects `joinup`, deployment starts the container with:

```bash
docker run ... --network joinup ...
```

Network connectivity is scoped to the Agent host. If two services select the same
project network but run on different Agents, Docker creates or uses separate local
bridge networks with the same name. Those containers cannot communicate through
Docker service names.

## Data Model

Add a project network entity:

```text
ProjectNetwork
- id
- project_id
- name
- docker_name
- driver
- created_at
- updated_at
```

Field rules:

- `name`: user-facing display name, required.
- `docker_name`: actual Docker network name, required and globally unique in the
  control plane.
- `driver`: fixed to `bridge` in the first version.

Update service configuration:

```text
DockerService
- network_id
```

`network_id` is optional. Empty means the container uses Docker's default network
behavior. The old free-text `network` service configuration is not preserved as a
supported API. It can be removed or replaced by a derived response field when useful
for display.

## Backend API

Add project-scoped network endpoints:

```text
GET    /api/projects/{project_id}/networks
POST   /api/projects/{project_id}/networks
PUT    /api/projects/{project_id}/networks/{network_id}
DELETE /api/projects/{project_id}/networks/{network_id}
```

Payload:

```json
{
  "name": "Joinup",
  "docker_name": "joinup"
}
```

Response:

```json
{
  "id": "...",
  "project_id": "...",
  "name": "Joinup",
  "docker_name": "joinup",
  "driver": "bridge",
  "created_at": "...",
  "updated_at": "..."
}
```

Validation:

- Project must exist.
- `name` and `docker_name` are required.
- `docker_name` must be globally unique in the control plane. Docker network names
  are host-wide on each Agent, so allowing different projects to reuse the same
  Docker name can accidentally connect unrelated services when they deploy to the
  same Agent.
- `driver` is always `bridge`; clients do not choose it.
- Deleting a network used by any service in the project returns a conflict error.
- A service can only reference a network from the same project.

## Deployment Flow

When a deployment starts:

1. Resolve the service's optional `network_id`.
2. If no network is selected, keep the current Docker run behavior without
   `--network`.
3. If a network is selected, add a deployment step named `Ensure Docker network`.
4. Run:

   ```bash
   docker network inspect <docker_name>
   ```

5. If inspect succeeds, continue.
6. If inspect reports the network is missing, run:

   ```bash
   docker network create --driver bridge <docker_name>
   ```

7. If network creation succeeds, continue.
8. If inspect or create fails for another reason, mark the deployment failed and
   record stdout/stderr on the network step.
9. Start the container with:

   ```bash
   docker run ... --network <docker_name> <image>
   ```

The deployment step order is:

```text
Pull image
Ensure Docker network
Inspect old container
Stop old container
Remove old container
Run new container
Verify container running
HTTP health check
```

Running the network ensure step before old-container removal prevents a missing or
misconfigured network from stopping a currently running service.

## Frontend

Add project network management to the project detail experience:

- List project networks.
- Create a network with display name and Docker network name.
- Edit display name and Docker network name.
- Delete a network when it is not used by services.
- Show `bridge` as fixed driver text, not as an editable field.

Update service creation and service configuration:

- Replace the free-text network input with a select control.
- Options include:
  - `No project network`
  - Each project network as `{name} / {docker_name}`
- Submit `network_id` instead of a free-text network name.

The UI should communicate the first-version scope in concise product language:

- Networks are local Docker bridge networks.
- Services that need to communicate through the selected network must run on the
  same Agent.

## Error Handling

Backend API errors:

- Missing project or network returns 404.
- Duplicate `docker_name` returns 409.
- Deleting an in-use network returns 409.
- Referencing a network from another project returns 422.

Deployment errors:

- Network inspect/create failure fails the deployment.
- The deployment step stores the exact command, exit code, stdout, and stderr.
- Existing container removal should not happen before a failed network ensure step.

## Testing

Backend unit tests:

- Create, list, update, and delete project networks.
- Reject duplicate Docker network names across the control plane.
- Reject deleting a network referenced by a service.
- Reject assigning a service to a network from another project.
- Persist and reload a service `network_id`.

Deployment tests:

- Service without `network_id` keeps the existing `docker run` behavior.
- Service with `network_id` runs `docker network inspect`.
- Missing network triggers `docker network create --driver bridge`.
- Successful network ensure adds `--network <docker_name>` to `docker run`.
- Network ensure failure marks deployment failed.
- Network ensure failure happens before old-container stop/remove.

Frontend tests:

- Service form converts selected network to `network_id`.
- Network select displays project networks and an empty option.
- Project network list supports create/edit/delete states.
- Delete action shows API conflict errors for in-use networks.

## Rollout

Because backward compatibility is not required, implementation may:

- Replace the service `network` field with `network_id` in schemas, forms, tests,
  and persistence.
- Remove old free-text network parsing and UI.
- Update existing tests to use project networks where network behavior matters.

The resulting model should treat Docker networks as project-owned resources rather
than arbitrary strings attached to services.
