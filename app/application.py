"""Application composition root shared by FastAPI and Celery.

Importing this module constructs exactly one process-local dependency container
and binds it to the concrete Celery application.  Celery imports this module
explicitly from its ``-A`` entrypoint, so task injection never depends on an
unrelated API or business-module import happening first.
"""

from dishka.integrations.celery import setup_dishka as setup_celery_dishka

from .infrastructure.celery.app import celery_app
from .bootstrap.container import create_application_container


container = create_application_container(celery=celery_app)
setup_celery_dishka(container=container, app=celery_app)
