from sqlalchemy import Column, DateTime, ForeignKey, Index, JSON, String, Table, Text, UniqueConstraint

from ...infrastructure.database.base import metadata


delivery_runs = Table(
    "delivery_runs",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("project_id", String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("service_id", String(64), ForeignKey("services.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("github_delivery_id", String(100), nullable=False),
    Column("git_branch", String(300), nullable=False),
    Column("commit_sha", String(80), nullable=False),
    Column("commit_message", Text, nullable=False, default=""),
    Column("github_username", String(200), nullable=False, default=""),
    Column("github_avatar_url", Text, nullable=False, default=""),
    Column("github_profile_url", Text, nullable=False, default=""),
    Column("pushed_at", DateTime(timezone=True), nullable=False),
    Column("service_config_snapshot", JSON, nullable=False, default=dict),
    Column("trigger_payload", JSON, nullable=False, default=dict),
    Column("status", String(40), nullable=False, index=True),
    Column("image_build_id", String(64), nullable=True),
    Column("error_message", Text, nullable=False, default=""),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("started_at", DateTime(timezone=True), nullable=True),
    Column("finished_at", DateTime(timezone=True), nullable=True),
    UniqueConstraint("github_delivery_id", "service_id", name="uq_delivery_github_service"),
    Index("ix_delivery_service_branch_status", "service_id", "git_branch", "status"),
    Index("ix_delivery_service_pushed_at", "service_id", "pushed_at"),
)

delivery_targets = Table(
    "delivery_targets",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("delivery_run_id", String(64), ForeignKey("delivery_runs.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("environment_name", String(80), nullable=False),
    Column("status", String(40), nullable=False),
    Column("deployment_id", String(64), nullable=True),
    Column("environment_config_snapshot", JSON, nullable=False, default=dict),
    Column("snapshot_captured_at", DateTime(timezone=True), nullable=True),
    Column("error_message", Text, nullable=False, default=""),
    UniqueConstraint("delivery_run_id", "environment_name", name="uq_delivery_target_environment"),
)
