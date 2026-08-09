from __future__ import annotations

import os
from pathlib import Path
import signal
import subprocess
import sys
import time


SHUTDOWN_TIMEOUT_SECONDS = 10
PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _migration_command() -> list[str]:
    return [
        sys.executable,
        "-m",
        "alembic",
        "-c",
        str(PROJECT_ROOT / "alembic.ini"),
        "upgrade",
        "head",
    ]


def _commands() -> list[list[str]]:
    port = os.getenv("PORT", "8000")
    # Keep build execution, low-priority monitoring, and scheduling in
    # separate processes. A slow sampler must never occupy the one worker that
    # advances a delivery or build.
    concurrency = os.getenv("CELERY_WORKER_CONCURRENCY", "1")
    monitoring_concurrency = os.getenv("CELERY_MONITORING_WORKER_CONCURRENCY", "1")
    api_command = [
        sys.executable,
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        "0.0.0.0",
        "--port",
        port,
    ]
    if os.getenv("UVICORN_RELOAD", "").lower() in {"1", "true", "yes", "on"}:
        api_command.append("--reload")
    return [
        api_command,
        [sys.executable, "-m", "app.workflow_dispatcher"],
        [
            sys.executable,
            "-m",
            "celery",
            "-A",
            "app.celery_app:celery_app",
            "worker",
            "--loglevel=INFO",
            "--queues=execution",
            f"--concurrency={concurrency}",
        ],
        [
            sys.executable,
            "-m",
            "celery",
            "-A",
            "app.celery_app:celery_app",
            "worker",
            "--loglevel=INFO",
            "--queues=monitoring",
            f"--concurrency={monitoring_concurrency}",
        ],
        [
            sys.executable,
            "-m",
            "celery",
            "-A",
            "app.celery_app:celery_app",
            "beat",
            "--loglevel=INFO",
        ],
    ]


def main() -> int:
    migration = subprocess.run(_migration_command(), check=False)
    if migration.returncode != 0:
        print(
            f"[process-manager] database migration failed with code "
            f"{migration.returncode}; child processes were not started",
            file=sys.stderr,
            flush=True,
        )
        return migration.returncode if migration.returncode > 0 else 1

    processes: list[subprocess.Popen[bytes]] = []
    try:
        for command in _commands():
            processes.append(subprocess.Popen(command))
    except Exception:
        for process in processes:
            process.terminate()
        for process in processes:
            process.wait()
        raise
    stopping = False

    def stop(_signum: int, _frame: object) -> None:
        nonlocal stopping
        stopping = True
        for process in processes:
            if process.poll() is None:
                process.terminate()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    exit_code = 0
    try:
        while not stopping:
            for process in processes:
                code = process.poll()
                if code is not None:
                    exit_code = code
                    command_name = " ".join(process.args) if isinstance(process.args, list) else str(process.args)
                    if code < 0:
                        signal_name = signal.Signals(-code).name
                        print(
                            f"[process-manager] child terminated by {signal_name}: {command_name}",
                            file=sys.stderr,
                            flush=True,
                        )
                    else:
                        print(
                            f"[process-manager] child exited with code {code}: {command_name}",
                            file=sys.stderr,
                            flush=True,
                        )
                    stopping = True
                    break
            time.sleep(0.2)
    finally:
        stop(signal.SIGTERM, None)
        deadline = time.monotonic() + SHUTDOWN_TIMEOUT_SECONDS
        for process in processes:
            remaining = max(0, deadline - time.monotonic())
            try:
                process.wait(timeout=remaining)
            except subprocess.TimeoutExpired:
                process.kill()
        for process in processes:
            process.wait()
    # Python represents signal termination as a negative return code.  Convert
    # it to the conventional shell/container form (128 + signal number).
    return 128 + (-exit_code) if exit_code < 0 else exit_code


if __name__ == "__main__":
    raise SystemExit(main())
