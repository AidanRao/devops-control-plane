from dishka.integrations.celery import FromDishka, inject

from ...infrastructure.celery.app import celery_app
from .service import ImageRegistryService


@celery_app.task(name="devops.sync_image_registries")
@inject
def sync_image_registries(
    image_registry_service: FromDishka[ImageRegistryService],
) -> dict:
    synced = 0
    failed = 0
    for repository in image_registry_service.list_repositories():
        try:
            image_registry_service.sync_tags(repository.id)
            synced += 1
        except Exception:
            failed += 1
    return {"synced": synced, "failed": failed}

