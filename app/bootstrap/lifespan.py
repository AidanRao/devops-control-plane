from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from ..infrastructure.database import init_database


@asynccontextmanager
async def application_lifespan(app: FastAPI):
    """Initialize process resources and reliably close the DI container."""

    init_database()
    try:
        yield
    finally:
        app.state.container.close()
