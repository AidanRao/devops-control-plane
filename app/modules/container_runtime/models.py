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

container_resource_samples = Table(
    "container_resource_samples",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("agent_id", String(200), nullable=False, index=True),
    Column("container_name", String(300), nullable=False, index=True),
    Column("sampled_at", DateTime(timezone=True), nullable=False, index=True),
    Column("cpu_percent", Float, nullable=True),
    Column("memory_usage", String(100), nullable=False, default=""),
    Column("memory_limit", String(100), nullable=False, default=""),
    Column("memory_percent", Float, nullable=True),
    Column("disk_read_bytes", Integer, nullable=True),
    Column("disk_write_bytes", Integer, nullable=True),
    Column("network_rx_bytes", Integer, nullable=True),
    Column("network_tx_bytes", Integer, nullable=True),
)

Index(
    "ix_container_resource_lookup",
    container_resource_samples.c.agent_id,
    container_resource_samples.c.container_name,
    container_resource_samples.c.sampled_at,
)

container_runtime_snapshots = Table(
    "container_runtime_snapshots",
    metadata,
    Column("agent_id", String(200), primary_key=True),
    Column("container_name", String(300), primary_key=True),
    Column("sampled_at", DateTime(timezone=True), nullable=False, index=True),
    Column("payload", JSON, nullable=False),
)
