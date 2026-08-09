from __future__ import annotations

import asyncio

from dishka.integrations.celery import FromDishka, inject

from ...infrastructure.celery.app import celery_app
from .engine import WorkflowEngine


@celery_app.task(name="devops.execute_workflow")
@inject
def execute_workflow(
    run_id: str,
    engine: FromDishka[WorkflowEngine],
) -> None:
    asyncio.run(engine.tick(run_id))
