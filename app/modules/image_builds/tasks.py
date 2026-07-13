from __future__ import annotations

import asyncio
from dataclasses import asdict
from dishka.integrations.celery import FromDishka, inject

from ...infrastructure.celery.app import celery_app
from ..tasks.context import current_task_id
from ..tasks.domain import TaskStatus
from ..tasks.execution import _fail, _finish, _start_task, task_repository
from .prechecks import BuildPrecheckInput, BuildPrecheckService
from .service import ImageBuildService


@celery_app.task(bind=True, name="devops.run_image_build", max_retries=2)
@inject
def run_image_build(
    self,
    task_id: str,
    image_build_service: FromDishka[ImageBuildService],
) -> dict:
    task = _start_task(task_id)
    if task is None or task.status in {TaskStatus.CANCELLED, TaskStatus.SUCCEEDED}:
        return {}
    build = image_build_service.get_build(task.resource_id)
    if build is None:
        raise ValueError("image build not found")
    if build.status in {"Pending", "Failed", "Cancelled"}:
        build.status = "Running"
        image_build_service.repository.save_build(build)
    token = current_task_id.set(task_id)
    try:
        build = asyncio.run(image_build_service.run_build_job(build.id))
        result = {"build_id": build.id, "status": build.status}
        _finish(task_id, build.status, result)
        return result
    except (ConnectionError, TimeoutError) as exc:
        raise self.retry(exc=exc, countdown=min(120, 2 ** self.request.retries))
    except Exception as exc:
        _fail(task_id, exc)
        raise
    finally:
        current_task_id.reset(token)


@celery_app.task(bind=True, name="devops.run_build_precheck", max_retries=1)
@inject
def run_build_precheck(
    self,
    task_id: str,
    build_precheck_service: FromDishka[BuildPrecheckService],
) -> dict:
    task = _start_task(task_id)
    if task is None or task.status in {TaskStatus.CANCELLED, TaskStatus.SUCCEEDED}:
        return {}
    token = current_task_id.set(task_id)
    try:
        precheck = build_precheck_service.start(BuildPrecheckInput(**task.input))
        def persist_progress(current) -> None:
            task_repository.update_result(
                task_id,
                {
                    "precheck_id": current.id,
                    "status": current.status,
                    "groups": [asdict(group) for group in current.groups],
                },
                expected={TaskStatus.RUNNING},
            )

        precheck = asyncio.run(
            build_precheck_service.run(precheck.id, persist_progress)
        )
        result = {
            "precheck_id": precheck.id,
            "status": precheck.status,
            "groups": [asdict(group) for group in precheck.groups],
        }
        _finish(task_id, precheck.status, result)
        return result
    except Exception as exc:
        _fail(task_id, exc)
        raise
    finally:
        current_task_id.reset(token)

