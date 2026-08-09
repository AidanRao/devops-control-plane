from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from ..infrastructure.database import SessionLocal
from .workflow_reconciliation import reconcile_persisted_workflows


@asynccontextmanager
async def application_lifespan(app: FastAPI):
    """Initialize process resources and reliably close the DI container."""

    reconcile_persisted_workflows(SessionLocal)
    try:
        yield
    finally:
        app.state.container.close()
