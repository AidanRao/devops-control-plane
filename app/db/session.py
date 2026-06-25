from __future__ import annotations

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from ..config import settings
from .schema import metadata


engine = create_engine(settings.DATABASE_URL, future=True, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, future=True)


def ensure_service_build_columns(target_engine) -> None:
    inspector = inspect(target_engine)
    if "services" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("services")}
    statements = []
    if "default_git_branch" not in existing:
        statements.append(
            "ALTER TABLE services ADD COLUMN "
            "default_git_branch VARCHAR(300) NOT NULL DEFAULT 'main'"
        )
    if "dockerfile_path" not in existing:
        statements.append(
            "ALTER TABLE services ADD COLUMN "
            "dockerfile_path TEXT NOT NULL DEFAULT 'Dockerfile'"
        )

    with target_engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))


def init_database() -> None:
    metadata.create_all(engine)
    ensure_service_build_columns(engine)
