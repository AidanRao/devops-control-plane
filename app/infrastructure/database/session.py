from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from ...core.config import settings
from . import model_registry as _model_registry


_postgres_options = (
    {
        "connect_args": {"connect_timeout": settings.DATABASE_CONNECT_TIMEOUT_SECONDS},
        "pool_size": settings.DATABASE_POOL_SIZE,
        "max_overflow": settings.DATABASE_MAX_OVERFLOW,
        "pool_timeout": settings.DATABASE_POOL_TIMEOUT_SECONDS,
        "pool_recycle": 1800,
    }
    if settings.DATABASE_URL.startswith("postgresql")
    else {}
)

engine = create_engine(settings.DATABASE_URL, future=True, pool_pre_ping=True, **_postgres_options)
SessionLocal = sessionmaker(bind=engine, future=True)
