from __future__ import annotations

import signal
import time

from .bootstrap.container import create_application_container
from .modules.agents.commands import DurableAgentCommandStore
from .modules.workflows.dispatcher import WorkflowOutboxDispatcher


def main() -> int:
    container = create_application_container()
    dispatcher = container.get(WorkflowOutboxDispatcher)
    command_store = container.get(DurableAgentCommandStore)
    stopping = False
    next_command_reconciliation = 0.0

    def stop(_signum: int, _frame: object) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        while not stopping:
            now = time.monotonic()
            if now >= next_command_reconciliation:
                dispatcher.reconcile_stale_attempts()
                command_store.reconcile_stale_commands()
                next_command_reconciliation = now + 1.0
            dispatched = dispatcher.dispatch_once()
            if dispatched == 0:
                time.sleep(0.5)
    finally:
        container.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
