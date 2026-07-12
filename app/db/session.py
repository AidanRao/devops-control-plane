from __future__ import annotations

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from ..config import settings
from .schema import metadata


engine = create_engine(settings.DATABASE_URL, future=True, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, future=True)


def init_database() -> None:
    with engine.begin() as connection:
        if connection.dialect.name == "postgresql":
            # API and Celery processes may start at the same time. PostgreSQL's
            # create_all existence checks are not atomic, so serialize the
            # initial schema creation across processes.
            connection.execute(text("SELECT pg_advisory_xact_lock(6420260712)"))
        metadata.create_all(connection)
