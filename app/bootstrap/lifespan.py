from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from ..infrastructure.database import SessionLocal, init_database
from .task_reconciliation import reconcile_persisted_tasks


@asynccontextmanager
async def application_lifespan(app: FastAPI):
    """Initialize process resources and reliably close the DI container."""

    init_database()
    reconcile_persisted_tasks(SessionLocal)
    try:
        yield
    finally:
        app.state.container.close()
