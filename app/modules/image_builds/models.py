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

image_builds = Table(
    "image_builds",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("project_id", String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("service_id", String(64), ForeignKey("services.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("agent_id", String(200), nullable=False),
    Column("git_repository", Text, nullable=False),
    Column("git_branch", String(300), nullable=False),
    Column("build_context_dir", Text, nullable=False),
    Column("image_tag", String(200), nullable=False),
    Column("resolved_image", String(700), nullable=False),
    Column("multi_platform_build_enabled", Boolean, nullable=False, default=False),
    Column("build_platforms", JSON, nullable=False, default=list),
    Column("build_timeout_minutes", Integer, nullable=False, default=10),
    Column("build_number", Integer, nullable=False, default=0),
    Column("commit_sha", String(80), nullable=False, default=""),
    Column("trigger_type", String(40), nullable=False, default="Manual"),
    Column("trigger_ref", String(400), nullable=False, default=""),
    Column("trigger_payload", JSON, nullable=False, default=dict),
    Column("delivery_run_id", String(64), ForeignKey("delivery_runs.id", ondelete="SET NULL"), nullable=True, index=True),
    Column("status", String(40), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("started_at", DateTime(timezone=True), nullable=True),
    Column("finished_at", DateTime(timezone=True), nullable=True),
)

image_build_steps = Table(
    "image_build_steps",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("build_id", String(64), ForeignKey("image_builds.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("name", String(120), nullable=False),
    Column("status", String(40), nullable=False),
    Column("command", Text, nullable=False, default=""),
    Column("stdout", Text, nullable=False, default=""),
    Column("stderr", Text, nullable=False, default=""),
    Column("started_at", DateTime(timezone=True), nullable=True),
    Column("finished_at", DateTime(timezone=True), nullable=True),
    Column("exit_code", Integer, nullable=True),
)
