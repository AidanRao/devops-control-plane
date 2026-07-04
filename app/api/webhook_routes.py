from __future__ import annotations

import json

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request

from ..config import settings
from ..deployments.github_webhooks import (
    parse_github_push,
    repository_matches,
    verify_github_signature,
)


def create_github_webhook_router(
    image_build_service,
    service_repository,
    build_number_store,
) -> APIRouter:
    router = APIRouter()

    @router.post("/webhooks/github")
    async def github_webhook(request: Request, background_tasks: BackgroundTasks) -> dict:
        body = await request.body()
        return handle_github_webhook_delivery(
            body=body,
            headers=dict(request.headers),
            background_tasks=background_tasks,
            image_build_service=image_build_service,
            service_repository=service_repository,
            build_number_store=build_number_store,
        )

    return router


def handle_github_webhook_delivery(
    *,
    body: bytes,
    headers: dict,
    background_tasks: BackgroundTasks,
    image_build_service,
    service_repository,
    build_number_store,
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
    print(f"raw body: {body.decode()}")
    print(f"headers: {headers}")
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

    candidates = [
        service
        for service in service_repository.list_services()
        if service.build_enabled
        and service.github_webhook_enabled
        and service.github_webhook_secret
    ]
    signed_candidates = [
        service
        for service in candidates
        if verify_github_signature(body, signature, service.github_webhook_secret)
    ]
    if candidates and not signed_candidates:
        raise HTTPException(status_code=403, detail="github signature mismatch")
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
    for service in signed_candidates:
        if not repository_matches(service.git_repository, event.repository_identities):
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
        background_tasks.add_task(image_build_service.run_build_job, build.id)
        queued.append({"service_id": service.id, "build_id": build.id})
    return {
        "status": "queued" if queued else "skipped",
        "queued": queued,
        "skipped": skipped,
    }
