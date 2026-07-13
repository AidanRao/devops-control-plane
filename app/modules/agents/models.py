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

agents = Table(
    "agents",
    metadata,
    Column("device_id", String(200), primary_key=True),
    Column("remark", String(100), nullable=True),
    Column("device_token", String(500), nullable=True),
    Column("token_expires_at", DateTime(timezone=True), nullable=True),
)

agent_presence = Table(
    "agent_presence",
    metadata,
    Column("agent_id", String(200), ForeignKey("agents.device_id", ondelete="CASCADE"), primary_key=True),
    Column("connection_id", String(64), nullable=False),
    Column("api_instance_id", String(200), nullable=False),
    Column("connected", Boolean, nullable=False),
    Column("last_heartbeat_at", DateTime(timezone=True), nullable=False),
    Column("metrics", JSON, nullable=False, default=dict),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

commands = Table(
    "commands",
    metadata,
    Column("task_uuid", String(64), primary_key=True),
    Column("command", Text, nullable=False),
    Column("targets", JSON, nullable=False, default=list),
    Column("work_dir", Text, nullable=True),
    Column("timeout_seconds", Integer, nullable=False),
    Column("idempotency_key", String(200), nullable=True),
    Column("status", String(40), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

command_results = Table(
    "command_results",
    metadata,
    Column("task_uuid", String(64), ForeignKey("commands.task_uuid", ondelete="CASCADE"), primary_key=True),
    Column("agent_id", String(200), primary_key=True),
    Column("status", String(40), nullable=False),
    Column("exit_code", Integer, nullable=True),
    Column("stdout", Text, nullable=True),
    Column("stderr", Text, nullable=True),
)

