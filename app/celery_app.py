"""Compatibility import for the infrastructure-owned Celery application."""

from .infrastructure.celery.app import celery_app

# Celery's ``-A app.celery_app:celery_app`` entrypoint must install the
# dependency container before workers finalize and wrap/execute tasks.
# Keeping this explicit avoids relying on incidental imports from FastAPI or a
# business package.
from . import application as _application  # noqa: E402,F401

__all__ = ["celery_app"]
