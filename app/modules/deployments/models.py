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

deployments = Table(
    "deployments",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("project_id", String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("service_id", String(64), ForeignKey("services.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("environment_name", String(80), nullable=False, default="production"),
    Column("target_agent_id", String(200), nullable=False),
    Column("container_name", String(200), nullable=False),
    Column("image_tag", String(200), nullable=False),
    Column("resolved_image", String(700), nullable=False),
    Column("image_digest", String(100), nullable=False, default=""),
    Column("image_repository_id", String(64), nullable=False, default=""),
    Column("delivery_run_id", String(64), ForeignKey("delivery_runs.id", ondelete="SET NULL"), nullable=True, index=True),
    Column("service_config_snapshot", JSON, nullable=False, default=dict),
    Column("environment_config_snapshot", JSON, nullable=False, default=dict),
    Column("workflow_run_id", String(64), ForeignKey("workflow_runs.id", ondelete="SET NULL"), nullable=True, unique=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
