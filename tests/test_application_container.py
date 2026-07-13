from types import SimpleNamespace

from app.bootstrap.container import create_application_container
from app.modules.deployments.runner import DockerDeploymentRunner
from app.modules.projects.service import ProjectService
from app.modules.services.service import ServiceService
from app.modules.tasks.repository import PostgresTaskRepository
from app.modules.tasks.service import TaskService


def test_application_container_accepts_explicit_dependencies():
    session_factory = object()
    celery = object()
    app_settings = SimpleNamespace(
        GITHUB_APP_ID="app-id",
        GITHUB_APP_PRIVATE_KEY="private-key",
        GITHUB_API_URL="https://api.example.test",
        CELERY_BROKER_URL="redis://localhost:6379/9",
    )

    container = create_application_container(
        session_factory=session_factory,
        app_settings=app_settings,
        celery=celery,
        registry_client_factory=lambda _registry: None,
    )

    task_service = container.get(TaskService)
    assert task_service.repository is container.get(PostgresTaskRepository)
    assert task_service.celery_app is celery
    assert container.get(ServiceService).repository.session_factory is session_factory
    assert container.get(DockerDeploymentRunner).executor.command_store.session_factory is session_factory
    container.close()


def test_application_container_factory_returns_isolated_graphs():
    first = create_application_container()
    second = create_application_container()

    assert first is not second
    assert first.get(ProjectService) is not second.get(ProjectService)
    assert first.get(PostgresTaskRepository) is not second.get(PostgresTaskRepository)
    first.close()
    second.close()


def test_celery_entrypoint_installs_dishka_container_before_task_imports():
    from app.celery_app import celery_app

    assert celery_app.conf.get("dishka_container") is not None


def test_worker_process_replaces_inherited_dishka_container(monkeypatch):
    from app import celery_tasks
    inherited = SimpleNamespace(closed=False)
    inherited.close = lambda: setattr(inherited, "closed", True)
    child = object()
    fake_app = SimpleNamespace(conf={"dishka_container": inherited})
    monkeypatch.setattr(celery_tasks, "init_database", lambda: None)
    monkeypatch.setattr(celery_tasks, "reconcile_persisted_tasks", lambda _factory: 0)
    monkeypatch.setattr(celery_tasks, "current_app", fake_app)
    monkeypatch.setattr(celery_tasks, "create_application_container", lambda: child)

    celery_tasks.initialize_worker_process()

    assert inherited.closed
    assert fake_app.conf["dishka_container"] is child
