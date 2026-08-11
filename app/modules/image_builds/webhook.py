from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Request

from ...core.config import settings
from ...shared.deployment_snapshots import SnapshotEncryptionError
from .github_webhooks import parse_github_push, verify_github_signature


def create_github_webhook_router(
    delivery_service,
    service_repository,
    workflow_launcher,
) -> APIRouter:
    router = APIRouter()

    @router.post("/github/webhook")
    async def github_webhook(request: Request) -> dict:
        body = await request.body()
        return await handle_github_webhook_delivery(
            body=body,
            headers=dict(request.headers),
            delivery_service=delivery_service,
            service_repository=service_repository,
            workflow_launcher=workflow_launcher,
        )

    return router


async def handle_github_webhook_delivery(
    *,
    body: bytes,
    headers: dict,
    delivery_service,
    service_repository,
    workflow_launcher,
) -> dict:
    normalized_headers = {str(key).lower(): value for key, value in headers.items()}
    event_name = normalized_headers.get("x-github-event", "")
    delivery_id = normalized_headers.get("x-github-delivery", "")
    signature = normalized_headers.get("x-hub-signature-256", "")
    if not delivery_id:
        raise HTTPException(status_code=401, detail="github delivery id is required")
    if event_name == "ping":
        return {"status": "ok", "queued": [], "skipped": []}
    if event_name != "push":
        return {
            "status": "skipped",
            "queued": [],
            "skipped": [{"reason": "unsupported event"}],
        }
    if not settings.GITHUB_APP_WEBHOOK_SECRET:
        raise HTTPException(status_code=503, detail="GitHub App webhook secret is not configured")
    if not verify_github_signature(body, signature, settings.GITHUB_APP_WEBHOOK_SECRET):
        raise HTTPException(status_code=403, detail="github signature mismatch")
    try:
        payload = json.loads(body.decode() or "{}")
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="invalid json payload") from exc

    event = parse_github_push(payload, delivery_id=delivery_id, event_name=event_name)
    if not event.ref.startswith("refs/heads/"):
        return {
            "status": "skipped",
            "queued": [],
            "skipped": [{"reason": "non-branch ref"}],
        }
    if not event.commit_sha or set(event.commit_sha) == {"0"}:
        return {
            "status": "skipped",
            "queued": [],
            "skipped": [{"reason": "deleted branch"}],
        }

    candidates = [service for service in service_repository.list_services() if service.build_enabled]
    branch = event.ref.removeprefix("refs/heads/")
    queued = []
    skipped = []
    for service in candidates:
        if (
            service.github_installation_id != event.installation_id
            or service.github_repository_id != event.repository_id
        ):
            skipped.append({"service_id": service.id, "reason": "repository mismatch"})
            continue
        environments = delivery_service.service_environment_repository.list_environments(service.id)
        matched = [
            environment
            for environment in environments
            if environment.branch_tracking.matches(branch)
        ]
        if not matched:
            skipped.append({"service_id": service.id, "reason": "no matching environment"})
            continue
        try:
            service_snapshot, environment_snapshots, captured_at = (
                delivery_service.capture_configuration(service, matched)
            )
            with workflow_launcher.unit_of_work():
                run = delivery_service.enqueue_github_delivery(
                    project_id=service.project_id,
                    service_id=service.id,
                    github_delivery_id=delivery_id,
                    git_branch=branch,
                    commit_sha=event.commit_sha,
                    commit_message=event.commit_message,
                    github_metadata=event.github_metadata,
                    pushed_at=captured_at,
                    service_config_snapshot=service_snapshot,
                    environment_snapshots=environment_snapshots,
                    trigger_payload=event.audit_payload,
                    environment_names=[
                        environment.environment_name for environment in matched
                    ],
                )
                for superseded_workflow_id in (
                    delivery_service.repository.supersede_queued(
                        service.id,
                        branch,
                        exclude_id=run.id,
                    )
                ):
                    workflow_launcher.cancel(
                        superseded_workflow_id,
                        reason="Superseded",
                    )
                workflow = workflow_launcher.start(
                    workflow_type="delivery",
                    workflow_input={
                        "delivery_run_id": run.id,
                        "project_id": service.project_id,
                        "service_id": service.id,
                        "trigger": "github-webhook",
                        "delivery_id": delivery_id,
                    },
                    resource_type="delivery-run",
                    resource_id=run.id,
                    project_id=service.project_id,
                    idempotency_key=f"github:{delivery_id}:{service.id}",
                )
        except SnapshotEncryptionError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            skipped.append({"service_id": service.id, "reason": str(exc)})
            continue
        queued.append({
            "service_id": service.id,
            "delivery_run_id": run.id,
            "workflow_run_id": workflow.id,
        })
    return {
        "status": "queued" if queued else "skipped",
        "queued": queued,
        "skipped": skipped,
    }
