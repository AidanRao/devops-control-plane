"""Celery worker lifecycle and compatibility task exports."""

from celery import current_app
from celery.signals import worker_process_init, worker_process_shutdown
from dishka import Container
from dishka.integrations.celery import setup_dishka

from .bootstrap.container import create_application_container
from .bootstrap.task_reconciliation import reconcile_persisted_tasks
from .infrastructure.database import SessionLocal
from .modules.container_runtime.tasks import sample_container_resources
from .modules.deployments.tasks import run_deployment
from .modules.deliveries.tasks import run_delivery
from .modules.image_builds.tasks import run_build_precheck, run_image_build
from .modules.image_registries.tasks import sync_image_registries


@worker_process_init.connect
def initialize_worker_process(**_kwargs) -> None:
    reconcile_persisted_tasks(SessionLocal)
    existing_container = current_app.conf.get("dishka_container")
    if existing_container is not None:
        existing_container.close()
    container = create_application_container()
    setup_dishka(container=container, app=current_app)


@worker_process_shutdown.connect
def close_worker_container(**_kwargs) -> None:
    dishka_container: Container | None = current_app.conf.get("dishka_container")
    if dishka_container is not None:
        dishka_container.close()


__all__ = [
    "close_worker_container",
    "initialize_worker_process",
    "run_build_precheck",
    "run_deployment",
    "run_delivery",
    "run_image_build",
    "sample_container_resources",
    "sync_image_registries",
]
