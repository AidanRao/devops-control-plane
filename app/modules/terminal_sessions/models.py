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

terminal_sessions = Table(
    "terminal_sessions",
    metadata,
    Column("session_id", String(80), primary_key=True),
    Column(
        "device_id",
        String(200),
        ForeignKey("agents.device_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("status", String(40), nullable=False),
    Column("title", String(300), nullable=False),
    Column("shell", String(500), nullable=False),
    Column("cwd", Text, nullable=True),
    Column("env_summary", JSON, nullable=True),
    Column("cols", Integer, nullable=False),
    Column("rows", Integer, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("last_active_at", DateTime(timezone=True), nullable=False),
    Column("exit_code", Integer, nullable=True),
    Column("close_reason", Text, nullable=True),
    Column("agent_session_ref", String(300), nullable=True),
    Column("shell_pid", Integer, nullable=True),
)

terminal_replay_chunks = Table(
    "terminal_replay_chunks",
    metadata,
    Column("session_id", String(80), ForeignKey("terminal_sessions.session_id", ondelete="CASCADE"), primary_key=True),
    Column("seq", Integer, primary_key=True),
    Column("stream", String(40), nullable=False),
    Column("data", Text, nullable=False),
    Column("cwd", Text, nullable=False),
    Column("title", String(300), nullable=False),
    Column("is_binary", Boolean, nullable=False),
)
