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
    Column("os_family", String(20), nullable=False),
    Column("os_name", String(100), nullable=False),
    Column("os_version", String(100), nullable=False),
    Column("kernel_version", String(200), nullable=False),
    Column("architecture", String(64), nullable=False),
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

agent_command_requests = Table(
    "agent_command_requests",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("command", Text, nullable=False),
    Column("targets", JSON, nullable=False, default=list),
    Column("work_dir", Text, nullable=True),
    Column("timeout_seconds", Integer, nullable=False),
    Column("idempotency_key", String(200), nullable=True, unique=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

agent_commands = Table(
    "agent_commands",
    metadata,
    Column("id", String(64), primary_key=True),
    Column(
        "request_id",
        String(64),
        ForeignKey("agent_command_requests.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    ),
    Column("external_id", String(64), nullable=False, index=True),
    Column(
        "workflow_node_attempt_id",
        String(64),
        ForeignKey("workflow_node_attempts.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    ),
    Column(
        "log_stream_id",
        String(64),
        ForeignKey("execution_log_streams.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    ),
    Column(
        "agent_id",
        String(200),
        ForeignKey("agents.device_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("event", String(120), nullable=False),
    Column("operation", String(120), nullable=False),
    Column("payload", JSON, nullable=False, default=dict),
    Column("encrypted_payload", Text, nullable=True),
    Column("status", String(40), nullable=False),
    Column("attempt", Integer, nullable=False, default=1),
    Column("delivery_count", Integer, nullable=False, default=0),
    Column("deadline", DateTime(timezone=True), nullable=False),
    Column("result", JSON, nullable=False, default=dict),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("delivered_at", DateTime(timezone=True), nullable=True),
    Column("finished_at", DateTime(timezone=True), nullable=True),
    UniqueConstraint("external_id", "agent_id", name="uq_agent_command_external_agent"),
)
