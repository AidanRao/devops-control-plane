from __future__ import annotations

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Float,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    Index,
)

from ...infrastructure.database.base import metadata

tasks = Table(
    "tasks",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("type", String(80), nullable=False, index=True),
    Column("status", String(40), nullable=False, index=True),
    Column("celery_task_id", String(64), nullable=False, unique=True),
    Column("resource_type", String(80), nullable=False),
    Column("resource_id", String(64), nullable=False, index=True),
    Column("requested_by", String(200), nullable=False, default="system"),
    Column("idempotency_key", String(300), nullable=True, unique=True),
    Column("attempt", Integer, nullable=False, default=0),
    Column("max_attempts", Integer, nullable=False, default=3),
    Column("error_code", String(100), nullable=True),
    Column("error_message", Text, nullable=True),
    Column("input", JSON, nullable=False, default=dict),
    Column("result", JSON, nullable=False, default=dict),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("started_at", DateTime(timezone=True), nullable=True),
    Column("finished_at", DateTime(timezone=True), nullable=True),
)

agent_commands = Table(
    "agent_commands",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("task_id", String(64), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("agent_id", String(200), nullable=False, index=True),
    Column("event", String(120), nullable=False),
    Column("operation", String(120), nullable=False),
    Column("payload", JSON, nullable=False, default=dict),
    Column("status", String(40), nullable=False),
    Column("attempt", Integer, nullable=False, default=1),
    Column("delivery_count", Integer, nullable=False, default=0),
    Column("deadline", DateTime(timezone=True), nullable=False),
    Column("result", JSON, nullable=False, default=dict),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("delivered_at", DateTime(timezone=True), nullable=True),
    Column("finished_at", DateTime(timezone=True), nullable=True),
)

