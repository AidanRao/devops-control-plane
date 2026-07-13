import asyncio
from dishka.integrations.celery import FromDishka, inject

from ...infrastructure.celery.app import celery_app
from .service import ContainerRuntimeService


@celery_app.task(name="devops.sample_container_resources")
@inject
def sample_container_resources(
    container_runtime_service: FromDishka[ContainerRuntimeService],
) -> None:
    asyncio.run(container_runtime_service.sample_all_running_containers())

