# Container Resource History Design

## Goal

Support Docker Desktop-style resource history charts for managed service containers. The backend will periodically sample container CPU and memory stats, keep the samples only in process memory, and expose up to the last 6 hours for the service detail UI.

## Scope

This change is backend-only. It adds an in-memory history store, a background sampler, and a REST endpoint for reading history by project service.

Out of scope:

- Persisting samples to the database.
- Frontend chart rendering.
- Sampling containers that are not represented by configured services.
- Reconstructing history after a backend restart.

## API

Add:

`GET /api/projects/{project_id}/services/{service_id}/container/resources/history`

The endpoint returns the history for the service's current `(default_agent_id, container_name)` pair. Missing project or service returns the same mapped errors as existing container endpoints. An offline agent does not block reading already collected in-memory history.

Response shape:

```json
{
  "agent_id": "agent-1",
  "container_name": "billing-api",
  "items": [
    {
      "sampled_at": "2026-06-23T12:00:00Z",
      "cpu_percent": 12.5,
      "memory_usage": "128MiB",
      "memory_limit": "1GiB",
      "memory_percent": 12.5
    }
  ]
}
```

## Sampling

On FastAPI startup, start one background task owned by the container runtime service. The task loops at a base interval of 30 seconds and scans `service_repository.list_services()`.

For each service:

- Skip empty agent or container names.
- Skip offline agents.
- Use the existing Docker inspect and stats logic to sample only running containers.
- Ignore failures for one service and continue sampling the rest.

On shutdown, stop the background task cleanly.

## In-Memory Store

Key samples by `(agent_id, container_name)`. Each sample stores:

- `sampled_at`
- `cpu_percent`
- `memory_usage`
- `memory_limit`
- `memory_percent`

The store keeps only the last 6 hours. It compacts samples after each write so recent data stays dense and older data becomes sparse:

- `0-15m`: approximately 30-second granularity.
- `15m-1h`: approximately 2-minute granularity.
- `1h-6h`: approximately 10-minute granularity.

Compaction keeps the most recent sample for each bucket, so charts show fresh values while bounding memory per container.

## Components

- `ContainerResourceHistorySample`: domain dataclass for one point.
- `ContainerResourceHistory`: domain dataclass returned by service methods.
- `InMemoryContainerResourceHistoryStore`: thread-safe async store for append, compact, and list.
- `ContainerRuntimeService.sample_all_running_containers()`: samples all services once.
- `ContainerRuntimeService.start_resource_history_sampler()` and `stop_resource_history_sampler()`: lifecycle methods for the periodic task.
- REST schemas for resource history point and response.

## Error Handling

Sampling is best-effort. Docker command failures, parse errors, missing containers, and offline agents skip that service for that tick. The sampler should not raise out of its loop because a single container is broken.

The history endpoint validates project and service ownership but does not require the agent to be online. It returns an empty `items` list when no in-memory samples exist.

## Tests

Add backend tests for:

- Appending samples and pruning data older than 6 hours.
- Tiered compaction keeping recent points denser than old points.
- Sampling a running service stores Docker stats output.
- Sampling skips failed/offline services without preventing other services from being sampled.
- The API mapping returns history for a service-shaped domain object.
