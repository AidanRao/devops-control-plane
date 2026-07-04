# Runtime Operation Protocol

## 1. Purpose

This document defines the WebSocket protocol used by the control plane and
agents for automated runtime operations.

The protocol replaces command-string based automated deployment execution. The
control plane sends structured runtime operations to an agent. The agent owns the
local runtime implementation and executes the operation through Docker SDK,
Docker Engine API, or another local runtime implementation.

In the first version, all agents are expected to implement this protocol. The
automated deployment flow does not fall back to `command.push`.

## 2. Scope

Runtime operation events are used for automated deployment steps:

- Pulling images.
- Ensuring Docker networks.
- Inspecting, stopping, removing, and running containers.
- Connecting extra Docker networks.
- Verifying container state.
- Running HTTP health checks.

The existing `command.push` protocol may still exist for manual commands,
terminal-like workflows, debugging, or one-off operations. It is not used by the
automated deployment runner.

## 3. Non-Goals

- No legacy agent compatibility path.
- No automatic fallback from runtime operations to `command.push`.
- No command safety validation in this protocol.
- No parameter allowlist design in this protocol.
- No deployment rollback behavior in this protocol.
- No Kubernetes, Compose, or multi-runtime negotiation in version 1.
- No streaming stdout/stderr contract for runtime operations.

## 4. Event Summary

All frames use the existing WebSocket event envelope:

```json
{
  "type": "event",
  "event": "runtime.operation.push",
  "payload": {}
}
```

The protocol defines these events:

| Direction | Event | Required | Purpose |
| --- | --- | --- | --- |
| Control plane -> agent | `runtime.operation.push` | Yes | Request one runtime operation. |
| Agent -> control plane | `runtime.operation.accepted` | Yes | Confirm the operation was received and execution started. |
| Agent -> control plane | `runtime.operation.progress` | No | Report progress for long-running operations. |
| Agent -> control plane | `runtime.operation.result` | Yes | Report the final operation result. |
| Control plane -> agent | `runtime.operation.ack` | Yes | Confirm the final result was persisted. |

Each `runtime.operation.push` produces exactly one final
`runtime.operation.result`.

## 5. Common Conventions

### 5.1 Naming

Protocol fields use `camelCase`.

Backend Python models may use snake_case internally, but serialized WebSocket
payloads must use the field names shown in this document.

### 5.2 Time

All timestamp fields are Unix timestamps in milliseconds.

Examples:

```json
{
  "requestedAt": 1780000000000,
  "startedAt": 1780000000200,
  "finishedAt": 1780000003200
}
```

### 5.3 Runtime

Version 1 uses:

```json
{
  "protocolVersion": 1,
  "runtime": "docker"
}
```

`protocolVersion` and `runtime` are required. They are not used for legacy
fallback. They make protocol errors explicit and keep future protocol changes
bounded.

### 5.4 Operation Identity

The control plane creates stable identifiers before dispatching an operation:

- `operationId`: unique ID for this operation dispatch.
- `deploymentId`: deployment record ID.
- `stepId`: deployment step record ID.

The agent must echo all three identifiers in accepted, progress, result, and ack
related handling.

## 6. Operation Push

Event:

```text
runtime.operation.push
```

Payload:

```json
{
  "protocolVersion": 1,
  "operationId": "op-01JABCDEF0000000000000001",
  "deploymentId": "dep-01JABCDEF0000000000000001",
  "stepId": "step-01JABCDEF0000000000000001",
  "stepName": "Run new container",
  "runtime": "docker",
  "type": "container.run",
  "timeoutSeconds": 30,
  "spec": {},
  "requestedAt": 1780000000000
}
```

Fields:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `protocolVersion` | integer | Yes | Protocol version. Must be `1` for this document. |
| `operationId` | string | Yes | Unique operation dispatch ID. |
| `deploymentId` | string | Yes | Deployment ID owned by the control plane. |
| `stepId` | string | Yes | Deployment step ID owned by the control plane. |
| `stepName` | string | Yes | Human-readable step name shown in deployment details. |
| `runtime` | string | Yes | Runtime implementation. Version 1 uses `docker`. |
| `type` | string | Yes | Operation type. See section 11. |
| `timeoutSeconds` | integer | Yes | Maximum execution time for this operation. |
| `spec` | object | Yes | Operation-specific input. |
| `requestedAt` | integer | Yes | Control plane dispatch timestamp in milliseconds. |

## 7. Operation Accepted

Event:

```text
runtime.operation.accepted
```

Payload:

```json
{
  "operationId": "op-01JABCDEF0000000000000001",
  "deploymentId": "dep-01JABCDEF0000000000000001",
  "stepId": "step-01JABCDEF0000000000000001",
  "agentId": "agent-1",
  "acceptedAt": 1780000000100
}
```

The agent sends this after it validates the envelope and starts executing the
operation.

If the envelope is invalid or unsupported, the agent may skip `accepted` and send
a final `runtime.operation.result` with `status: "Failed"` and an appropriate
error code.

## 8. Operation Progress

Event:

```text
runtime.operation.progress
```

Payload:

```json
{
  "operationId": "op-01JABCDEF0000000000000001",
  "deploymentId": "dep-01JABCDEF0000000000000001",
  "stepId": "step-01JABCDEF0000000000000001",
  "agentId": "agent-1",
  "message": "Pulling image layer 3 of 8",
  "details": {
    "current": 3,
    "total": 8
  },
  "sentAt": 1780000001500
}
```

Progress is optional. It is useful for long-running operations such as image
pulls or health checks.

The control plane may display the latest progress message on the deployment
step, but progress events do not determine final success or failure.

## 9. Operation Result

Event:

```text
runtime.operation.result
```

Succeeded payload:

```json
{
  "operationId": "op-01JABCDEF0000000000000001",
  "deploymentId": "dep-01JABCDEF0000000000000001",
  "stepId": "step-01JABCDEF0000000000000001",
  "agentId": "agent-1",
  "status": "Succeeded",
  "code": "OK",
  "message": "",
  "details": {
    "containerId": "8f4c123",
    "imageId": "sha256:abc123"
  },
  "startedAt": 1780000000200,
  "finishedAt": 1780000003200,
  "sentAt": 1780000003210
}
```

Failed payload:

```json
{
  "operationId": "op-01JABCDEF0000000000000001",
  "deploymentId": "dep-01JABCDEF0000000000000001",
  "stepId": "step-01JABCDEF0000000000000001",
  "agentId": "agent-1",
  "status": "Failed",
  "code": "IMAGE_PULL_FAILED",
  "message": "pull access denied",
  "details": {
    "runtime": "docker",
    "dockerError": "repository does not exist or may require authorization"
  },
  "startedAt": 1780000000200,
  "finishedAt": 1780000003200,
  "sentAt": 1780000003210
}
```

Fields:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `operationId` | string | Yes | Operation dispatch ID from the push payload. |
| `deploymentId` | string | Yes | Deployment ID from the push payload. |
| `stepId` | string | Yes | Deployment step ID from the push payload. |
| `agentId` | string | Yes | Agent ID executing the operation. |
| `status` | string | Yes | Final status. See section 12. |
| `code` | string | Yes | Machine-readable result code. See section 13. |
| `message` | string | Yes | Human-readable result summary. Empty string is allowed on success. |
| `details` | object | Yes | Runtime-specific structured details. Use `{}` when empty. |
| `startedAt` | integer | Yes | Agent-side execution start time in milliseconds. |
| `finishedAt` | integer | Yes | Agent-side execution finish time in milliseconds. |
| `sentAt` | integer | Yes | Agent-side result send time in milliseconds. |

The control plane persists the final result on the matching deployment step.

## 10. Operation Ack

Event:

```text
runtime.operation.ack
```

Payload:

```json
{
  "operationId": "op-01JABCDEF0000000000000001",
  "deploymentId": "dep-01JABCDEF0000000000000001",
  "stepId": "step-01JABCDEF0000000000000001",
  "agentId": "agent-1",
  "receivedAt": 1780000003300
}
```

The control plane sends this after it persists the final
`runtime.operation.result`.

Version 1 does not require a retry or replay mechanism. The ack exists so the
agent has a clear cleanup point for any local pending result state.

## 11. Operation Types

### 11.1 `image.pull`

Pull an image on the agent host.

Spec:

```json
{
  "image": "registry.example.com/billing/api:20260628"
}
```

Success details:

```json
{
  "imageId": "sha256:abc123"
}
```

### 11.2 `network.ensure`

Ensure a Docker network exists.

Spec:

```json
{
  "name": "joinup",
  "driver": "bridge"
}
```

Rules:

- `driver` must be `bridge` in version 1.
- If the network already exists, the operation succeeds.
- If the network does not exist, the agent creates it.

Success details:

```json
{
  "networkId": "7f8a123",
  "created": false
}
```

### 11.3 `container.inspect`

Inspect whether a container exists.

Spec:

```json
{
  "containerName": "billing-api"
}
```

Rules:

- Existing container returns `Succeeded`.
- Missing container returns `Succeeded` with `exists: false`.
- Runtime errors return `Failed`.

Success details:

```json
{
  "exists": true,
  "containerId": "8f4c123",
  "state": "running"
}
```

Missing container success details:

```json
{
  "exists": false
}
```

### 11.4 `container.stop`

Stop an existing container.

Spec:

```json
{
  "containerName": "billing-api",
  "timeoutSeconds": 10
}
```

Rules:

- The control plane should send this operation only when a previous
  `container.inspect` reported `exists: true`.
- If the container is already stopped, the operation succeeds.

Success details:

```json
{
  "containerId": "8f4c123",
  "previousState": "running",
  "state": "exited"
}
```

### 11.5 `container.remove`

Remove an existing container.

Spec:

```json
{
  "containerName": "billing-api",
  "force": false
}
```

Rules:

- The control plane should send this operation only when a previous
  `container.inspect` reported `exists: true`.

Success details:

```json
{
  "containerName": "billing-api",
  "removed": true
}
```

### 11.6 `container.run`

Create and start a new container.

Spec:

```json
{
  "containerName": "billing-api",
  "image": "registry.example.com/billing/api:20260628",
  "detach": true,
  "restartPolicy": "unless-stopped",
  "ports": [
    {
      "hostPort": 8080,
      "containerPort": 80,
      "protocol": "tcp"
    }
  ],
  "env": {
    "APP_ENV": "prod"
  },
  "volumes": [
    {
      "source": "/data/billing",
      "target": "/app/data",
      "mode": "rw"
    }
  ],
  "networks": ["joinup-public"],
  "resources": {
    "memoryLimitMb": 512,
    "cpuLimit": 1.5
  }
}
```

Fields:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `containerName` | string | Yes | Container name. |
| `image` | string | Yes | Full image reference including tag. |
| `detach` | boolean | Yes | Must be `true` in deployment flow. |
| `restartPolicy` | string | Yes | Docker restart policy. |
| `ports` | array | Yes | Port mappings. Empty array means no published ports. |
| `env` | object | Yes | Environment variables. Empty object means no env values. |
| `volumes` | array | Yes | Volume mounts. Empty array means no mounts. |
| `networks` | array | Yes | Docker networks. Empty array means Docker default behavior. |
| `resources` | object | Yes | Runtime resource limits. |

Port mapping:

```json
{
  "hostPort": 8080,
  "containerPort": 80,
  "protocol": "tcp"
}
```

Volume mount:

```json
{
  "source": "/data/billing",
  "target": "/app/data",
  "mode": "rw"
}
```

Resource limits:

```json
{
  "memoryLimitMb": 512,
  "cpuLimit": 1.5
}
```

Rules:

- `memoryLimitMb: 0` means no explicit memory limit.
- `cpuLimit: 0` means no explicit CPU limit.
- If `networks` contains more than one network, the agent starts the container on
  the first network. Extra networks are attached by separate `network.connect`
  operations.

Success details:

```json
{
  "containerId": "8f4c123",
  "state": "running"
}
```

### 11.7 `network.connect`

Connect an existing container to an extra Docker network.

Spec:

```json
{
  "networkName": "joinup-private",
  "containerName": "billing-api"
}
```

Rules:

- If the container is already connected to the network, the operation succeeds.

Success details:

```json
{
  "networkName": "joinup-private",
  "containerName": "billing-api",
  "connected": true
}
```

### 11.8 `container.verifyRunning`

Verify that a container is running.

Spec:

```json
{
  "containerName": "billing-api"
}
```

Success details:

```json
{
  "containerId": "8f4c123",
  "running": true
}
```

### 11.9 `health.httpCheck`

Run an HTTP health check from inside the container or through the runtime's local
execution mechanism.

Spec:

```json
{
  "containerName": "billing-api",
  "url": "http://127.0.0.1:8080/health",
  "timeoutSeconds": 5,
  "intervalSeconds": 2,
  "retries": 5
}
```

Rules:

- The agent performs up to `retries` attempts.
- Each attempt uses `timeoutSeconds`.
- The agent waits `intervalSeconds` between failed attempts.
- The operation succeeds when any attempt receives a successful HTTP response.

Success details:

```json
{
  "attempts": 2,
  "statusCode": 200
}
```

Failed details:

```json
{
  "attempts": 5,
  "lastError": "connection refused"
}
```

## 12. Result Status

Final `runtime.operation.result.status` values:

| Status | Meaning |
| --- | --- |
| `Succeeded` | Operation completed successfully. |
| `Failed` | Operation completed with an error. |
| `TimedOut` | Operation exceeded `timeoutSeconds`. |
| `Cancelled` | Operation was cancelled before completion. |

`Unsupported` is not a final status in this protocol. Unsupported operation
types are represented as:

```json
{
  "status": "Failed",
  "code": "UNSUPPORTED_OPERATION"
}
```

## 13. Result Codes

Common codes:

| Code | Status | Meaning |
| --- | --- | --- |
| `OK` | `Succeeded` | Operation succeeded. |
| `INVALID_PROTOCOL_VERSION` | `Failed` | `protocolVersion` is not supported. |
| `INVALID_RUNTIME` | `Failed` | `runtime` is not supported. |
| `UNSUPPORTED_OPERATION` | `Failed` | `type` is not supported. |
| `INVALID_SPEC` | `Failed` | `spec` is malformed or incomplete. |
| `RUNTIME_UNAVAILABLE` | `Failed` | Docker or the local runtime is unavailable. |
| `OPERATION_TIMEOUT` | `TimedOut` | Operation exceeded its timeout. |
| `OPERATION_CANCELLED` | `Cancelled` | Operation was cancelled. |
| `AGENT_INTERNAL_ERROR` | `Failed` | Agent failed for an unexpected reason. |

Docker deployment codes:

| Code | Status | Meaning |
| --- | --- | --- |
| `IMAGE_PULL_FAILED` | `Failed` | Image pull failed. |
| `NETWORK_ENSURE_FAILED` | `Failed` | Network inspect or creation failed. |
| `CONTAINER_INSPECT_FAILED` | `Failed` | Container inspect failed for a runtime reason. |
| `CONTAINER_STOP_FAILED` | `Failed` | Container stop failed. |
| `CONTAINER_REMOVE_FAILED` | `Failed` | Container remove failed. |
| `CONTAINER_RUN_FAILED` | `Failed` | Container create or start failed. |
| `NETWORK_CONNECT_FAILED` | `Failed` | Extra network connection failed. |
| `CONTAINER_VERIFY_FAILED` | `Failed` | Container was not running after start. |
| `HEALTH_CHECK_FAILED` | `Failed` | HTTP health check failed. |

## 14. Deployment Step Mapping

The control plane maps the current deployment flow to runtime operations as
follows:

| Deployment step | Runtime operation |
| --- | --- |
| Pull image | `image.pull` |
| Ensure Docker network | `network.ensure` |
| Inspect old container | `container.inspect` |
| Stop old container | `container.stop` |
| Remove old container | `container.remove` |
| Run new container | `container.run` |
| Connect Docker network | `network.connect` |
| Verify container running | `container.verifyRunning` |
| HTTP health check | `health.httpCheck` |

For services without configured project networks, the control plane may keep a
skipped deployment step for display consistency. It must not send a
`network.ensure` operation when there are no networks.

For services without health check configuration, the control plane may keep a
skipped deployment step for display consistency. It must not send a
`health.httpCheck` operation.

## 15. Execution Rules

The control plane is responsible for deployment orchestration:

1. Create a deployment record.
2. Create a deployment step record.
3. Send one `runtime.operation.push`.
4. Wait for `runtime.operation.result`.
5. Persist the result on the deployment step.
6. Send `runtime.operation.ack`.
7. Continue to the next step or mark the deployment failed.

The agent is responsible for runtime execution:

1. Receive one `runtime.operation.push`.
2. Validate the common envelope and operation spec.
3. Send `runtime.operation.accepted` when execution starts.
4. Optionally send `runtime.operation.progress`.
5. Execute the operation through Docker SDK, Docker Engine API, or the local
   runtime implementation.
6. Send exactly one final `runtime.operation.result`.
7. Clean up local pending result state after `runtime.operation.ack`.

The control plane should treat a missing final result before timeout as a failed
operation with code `OPERATION_TIMEOUT`.

## 16. Example Deployment Sequence

```text
control plane -> agent: runtime.operation.push image.pull
agent -> control plane: runtime.operation.accepted
agent -> control plane: runtime.operation.progress
agent -> control plane: runtime.operation.result Succeeded OK
control plane -> agent: runtime.operation.ack

control plane -> agent: runtime.operation.push network.ensure
agent -> control plane: runtime.operation.accepted
agent -> control plane: runtime.operation.result Succeeded OK
control plane -> agent: runtime.operation.ack

control plane -> agent: runtime.operation.push container.inspect
agent -> control plane: runtime.operation.accepted
agent -> control plane: runtime.operation.result Succeeded OK details.exists=true
control plane -> agent: runtime.operation.ack

control plane -> agent: runtime.operation.push container.stop
agent -> control plane: runtime.operation.accepted
agent -> control plane: runtime.operation.result Succeeded OK
control plane -> agent: runtime.operation.ack

control plane -> agent: runtime.operation.push container.remove
agent -> control plane: runtime.operation.accepted
agent -> control plane: runtime.operation.result Succeeded OK
control plane -> agent: runtime.operation.ack

control plane -> agent: runtime.operation.push container.run
agent -> control plane: runtime.operation.accepted
agent -> control plane: runtime.operation.result Succeeded OK
control plane -> agent: runtime.operation.ack

control plane -> agent: runtime.operation.push container.verifyRunning
agent -> control plane: runtime.operation.accepted
agent -> control plane: runtime.operation.result Succeeded OK
control plane -> agent: runtime.operation.ack

control plane -> agent: runtime.operation.push health.httpCheck
agent -> control plane: runtime.operation.accepted
agent -> control plane: runtime.operation.result Succeeded OK
control plane -> agent: runtime.operation.ack
```

## 17. Minimal Backend Model Sketch

The backend WebSocket schema can represent the protocol with models shaped like:

```text
RuntimeOperationPushPayload
- protocolVersion: int
- operationId: str
- deploymentId: str
- stepId: str
- stepName: str
- runtime: str
- type: str
- timeoutSeconds: int
- spec: dict
- requestedAt: int

RuntimeOperationAcceptedPayload
- operationId: str
- deploymentId: str
- stepId: str
- agentId: str
- acceptedAt: int

RuntimeOperationProgressPayload
- operationId: str
- deploymentId: str
- stepId: str
- agentId: str
- message: str
- details: dict
- sentAt: int

RuntimeOperationResultPayload
- operationId: str
- deploymentId: str
- stepId: str
- agentId: str
- status: str
- code: str
- message: str
- details: dict
- startedAt: int
- finishedAt: int
- sentAt: int

RuntimeOperationAckPayload
- operationId: str
- deploymentId: str
- stepId: str
- agentId: str
- receivedAt: int
```

Specific operation specs can be added as typed models when the backend starts
constructing each operation.

## 18. Implementation Boundary

The automated deployment runner should depend on a runtime operation executor,
not on the command executor.

Target boundary:

```text
DeploymentService
  -> DockerDeploymentRunner
    -> RuntimeOperationExecutor
      -> WebSocket manager sends runtime.operation.push
```

The agent implements:

```text
runtime.operation.push handler
  -> Docker runtime adapter
    -> Docker SDK or Docker Engine API
  -> runtime.operation.result
```

`AgentCommandExecutor` remains available for command features outside automated
deployment.
