from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Request

from ..config import settings
from ..deployments.github_webhooks import parse_github_push, verify_github_signature


def create_github_webhook_router(
    image_build_service,
    service_repository,
    build_number_store,
    task_service,
) -> APIRouter:
    router = APIRouter()

    @router.post("/github/webhook")
    async def github_webhook(request: Request) -> dict:
        body = await request.body()
        return await handle_github_webhook_delivery(
            body=body,
            headers=dict(request.headers),
            image_build_service=image_build_service,
            service_repository=service_repository,
            build_number_store=build_number_store,
            task_service=task_service,
        )

    return router


async def handle_github_webhook_delivery(
    *,
    body: bytes,
    headers: dict,
    image_build_service,
    service_repository,
    build_number_store,
    task_service,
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
    if not event.commit_sha or set(event.commit_sha) == {"0"}:
        return {
            "status": "skipped",
            "queued": [],
            "skipped": [{"reason": "deleted branch"}],
        }

    candidates = [service for service in service_repository.list_services() if service.build_enabled]
    try:
        delivery_claimed = build_number_store.claim_delivery(
            delivery_id,
            settings.GITHUB_WEBHOOK_DELIVERY_TTL_SECONDS,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if not delivery_claimed:
        return {
            "status": "duplicate",
            "queued": [],
            "skipped": [{"reason": "duplicate delivery"}],
        }

    queued = []
    skipped = []
    for service in candidates:
        if (
            service.github_installation_id != event.installation_id
            or service.github_repository_id != event.repository_id
        ):
            skipped.append({"service_id": service.id, "reason": "repository mismatch"})
            continue
        expected_ref = f"refs/heads/{service.default_git_branch}"
        if event.ref != expected_ref:
            skipped.append({"service_id": service.id, "reason": "non-default branch"})
            continue
        try:
            build = image_build_service.start_auto_build_from_commit(
                service.project_id,
                service.id,
                event.ref,
                event.commit_sha,
                event.audit_payload,
            )
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            skipped.append({"service_id": service.id, "reason": str(exc)})
            continue
        try:
            task = task_service.submit(
                celery_task_name="devops.run_image_build",
                task_type="image-build",
                resource_type="image-build",
                resource_id=build.id,
                payload={
                    "project_id": service.project_id,
                    "service_id": service.id,
                    "trigger": "github-webhook",
                    "delivery_id": delivery_id,
                },
                idempotency_key=f"github:{delivery_id}:{service.id}",
            )
        except Exception:
            build_number_store.release_delivery(delivery_id)
            raise
        queued.append({"service_id": service.id, "build_id": build.id, "task_id": task.id})
    return {
        "status": "queued" if queued else "skipped",
        "queued": queued,
        "skipped": skipped,
    }
