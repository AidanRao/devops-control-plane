from types import SimpleNamespace

from app.process_manager import _commands, _migration_command, main


def test_commands_start_api_worker_and_beat(monkeypatch):
    monkeypatch.setenv("PORT", "9000")
    monkeypatch.setenv("CELERY_WORKER_CONCURRENCY", "2")

    api, dispatcher, worker, monitoring, beat = _commands()

    assert api[-1] == "9000"
    assert "uvicorn" in api
    assert "celery" in worker
    assert "--concurrency=2" in worker
    assert dispatcher[-1] == "app.workflow_dispatcher"
    assert "--queues=monitoring" in monitoring
    assert "beat" in beat


def test_commands_enable_api_reload_from_environment(monkeypatch):
    monkeypatch.setenv("UVICORN_RELOAD", "true")

    api, *_rest = _commands()

    assert "--reload" in api


def test_commands_default_to_one_worker_on_small_combined_container(monkeypatch):
    monkeypatch.delenv("CELERY_WORKER_CONCURRENCY", raising=False)

    _api, _dispatcher, worker, _monitoring, _beat = _commands()

    assert "--concurrency=1" in worker


def test_migration_command_upgrades_head_with_project_config():
    command = _migration_command()

    assert command[1:3] == ["-m", "alembic"]
    assert command[-2:] == ["upgrade", "head"]
    assert command[command.index("-c") + 1].endswith("/alembic.ini")


def test_main_does_not_start_children_when_migration_fails(monkeypatch):
    monkeypatch.setattr(
        "app.process_manager.subprocess.run",
        lambda *_args, **_kwargs: SimpleNamespace(returncode=7),
    )

    def fail_if_started(*_args, **_kwargs):
        raise AssertionError("child process must not start")

    monkeypatch.setattr("app.process_manager.subprocess.Popen", fail_if_started)

    assert main() == 7


def test_main_runs_migration_before_starting_children(monkeypatch):
    events: list[str] = []

    def run_migration(*_args, **_kwargs):
        events.append("migration")
        return SimpleNamespace(returncode=0)

    class FakeProcess:
        args = ["fake-child"]

        def __init__(self):
            self.returncode = 0

        def poll(self):
            return self.returncode

        def terminate(self):
            self.returncode = 0

        def wait(self, timeout=None):
            return self.returncode

        def kill(self):
            self.returncode = -9

    def start_child(_command):
        events.append("child")
        return FakeProcess()

    monkeypatch.setattr("app.process_manager.subprocess.run", run_migration)
    monkeypatch.setattr("app.process_manager.subprocess.Popen", start_child)

    assert main() == 0
    assert events == ["migration", "child", "child", "child", "child", "child"]
