from app.process_manager import _commands


def test_commands_start_api_worker_and_beat(monkeypatch):
    monkeypatch.setenv("PORT", "9000")
    monkeypatch.setenv("CELERY_WORKER_CONCURRENCY", "2")

    api, worker = _commands()

    assert api[-1] == "9000"
    assert "uvicorn" in api
    assert "celery" in worker
    assert "--beat" in worker
    assert "--concurrency=2" in worker


def test_commands_enable_api_reload_from_environment(monkeypatch):
    monkeypatch.setenv("UVICORN_RELOAD", "true")

    api, _worker = _commands()

    assert "--reload" in api


def test_commands_default_to_one_worker_on_small_combined_container(monkeypatch):
    monkeypatch.delenv("CELERY_WORKER_CONCURRENCY", raising=False)

    _, worker = _commands()

    assert "--concurrency=1" in worker
