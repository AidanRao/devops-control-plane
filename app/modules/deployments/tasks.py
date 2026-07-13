from __future__ import annotations

import asyncio
from dishka.integrations.celery import FromDishka, inject

from ...infrastructure.celery.app import celery_app
from ..tasks.context import current_task_id
from ..tasks.domain import TaskStatus
from ..tasks.execution import _fail, _finish, _start_task
from .service import DeploymentService


@celery_app.task(bind=True, name="devops.run_deployment", max_retries=2)
@inject
def run_deployment(
    self,
    task_id: str,
    deployment_service: FromDishka[DeploymentService],
) -> dict:
    task = _start_task(task_id)
    if task is None or task.status in {TaskStatus.CANCELLED, TaskStatus.SUCCEEDED}:
        return {}
    token = current_task_id.set(task_id)
    try:
        deployment = deployment_service.get_deployment(task.resource_id)
        if deployment is None:
            raise ValueError("deployment not found")
        if deployment.status in {"Pending", "Failed", "Cancelled"}:
            deployment.status = "Running"
            deployment_service.repository.save_deployment(deployment)
        deployment = asyncio.run(deployment_service.run_deployment_job(deployment.id))
        result = {"deployment_id": deployment.id, "status": deployment.status}
        _finish(task_id, deployment.status, result)
        return result
    except (ConnectionError, TimeoutError) as exc:
        raise self.retry(exc=exc, countdown=min(120, 2 ** self.request.retries))
    except Exception as exc:
        _fail(task_id, exc)
        raise
    finally:
        current_task_id.reset(token)
