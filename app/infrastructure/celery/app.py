"""Celery application configuration.

Task names and the legacy task module are intentionally retained so rolling
API/worker deployments keep consuming the same queues.
"""

from celery import Celery

from ...core.config import settings


celery_app = Celery(
    "devops-control-plane",
    broker=settings.CELERY_BROKER_URL,
    include=["app.celery_tasks"],
)

celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_track_started=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    broker_transport_options={
        "visibility_timeout": settings.CELERY_VISIBILITY_TIMEOUT_SECONDS,
    },
    task_ignore_result=True,
    task_annotations={
        "devops.run_image_build": {"soft_time_limit": 7200, "time_limit": 7500},
        "devops.run_deployment": {"soft_time_limit": 2700, "time_limit": 3000},
        "devops.run_delivery": {"soft_time_limit": 10800, "time_limit": 11100},
        "devops.run_build_precheck": {"soft_time_limit": 1200, "time_limit": 1500},
        "devops.sample_container_resources": {
            "soft_time_limit": 20,
            "time_limit": 25,
        },
    },
    timezone="Asia/Shanghai",
    beat_schedule={
        "sync-image-registries": {
            "task": "devops.sync_image_registries",
            "schedule": settings.IMAGE_REGISTRY_SYNC_INTERVAL_SECONDS,
        },
        "sample-container-resources": {
            "task": "devops.sample_container_resources",
            "schedule": 30.0,
            "options": {"expires": 25},
        },
    },
)
