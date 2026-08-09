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
    Column("service_id", String(64), ForeignKey("services.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("agent_id", String(200), ForeignKey("agents.device_id", ondelete="RESTRICT"), nullable=False),
    Column("git_repository", Text, nullable=False),
    Column("git_branch", String(300), nullable=False),
    Column("dockerfile_path", Text, nullable=False, default="Dockerfile"),
    Column("build_context_dir", Text, nullable=False),
    Column("github_installation_id", Integer, nullable=False, default=0),
    Column("github_repository_id", Integer, nullable=False, default=0),
    Column("github_repository_full_name", String(300), nullable=False, default=""),
    Column("image_repository_id", String(64), nullable=False),
    Column("image_tag", String(200), nullable=False),
    Column("resolved_image", String(700), nullable=False),
    Column("image_digest", String(100), nullable=False, default=""),
    Column("multi_platform_build_enabled", Boolean, nullable=False, default=False),
    Column("build_platforms", JSON, nullable=False, default=list),
    Column("build_timeout_minutes", Integer, nullable=False, default=10),
    Column("build_number", Integer, nullable=False, default=0),
    Column("commit_sha", String(80), nullable=False, default=""),
    Column("trigger_type", String(40), nullable=False, default="Manual"),
    Column("trigger_ref", String(400), nullable=False, default=""),
    Column("trigger_payload", JSON, nullable=False, default=dict),
    Column("delivery_run_id", String(64), ForeignKey("delivery_runs.id", ondelete="SET NULL"), nullable=True, index=True),
    Column("workflow_run_id", String(64), ForeignKey("workflow_runs.id", ondelete="SET NULL"), nullable=True, unique=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
