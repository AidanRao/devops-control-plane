from __future__ import annotations

import asyncio

from dishka.integrations.celery import FromDishka, inject

from ...infrastructure.celery.app import celery_app
from ..tasks.context import current_task_id
from ..tasks.domain import TaskStatus
from ..tasks.execution import _fail, _finish, _start_task
from .service import DeliveryBusy, DeliveryService


@celery_app.task(bind=True, name="devops.run_delivery", max_retries=None)
@inject
def run_delivery(self, task_id: str, delivery_service: FromDishka[DeliveryService]) -> dict:
    task = _start_task(task_id)
    if task is None or task.status in {TaskStatus.CANCELLED, TaskStatus.SUCCEEDED}:
        return {}
    token = current_task_id.set(task_id)
    try:
        run = asyncio.run(delivery_service.run(task.resource_id))
        result = {"delivery_run_id": run.id, "status": run.status}
        if run.status == "Superseded":
            _finish(task_id, "Succeeded", result)
        else:
            _finish(task_id, "Succeeded" if run.status in {"Succeeded", "PartiallyFailed"} else "Failed", result)
        return result
    except DeliveryBusy as exc:
        raise self.retry(exc=exc, countdown=5)
    except (ConnectionError, TimeoutError) as exc:
        raise self.retry(exc=exc, countdown=min(120, 2 ** self.request.retries))
    except Exception as exc:
        _fail(task_id, exc)
        raise
    finally:
        current_task_id.reset(token)
