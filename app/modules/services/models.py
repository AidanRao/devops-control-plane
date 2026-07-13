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

services = Table(
    "services",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("project_id", String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("name", String(100), nullable=False),
    Column("default_agent_id", String(200), nullable=False),
    Column("container_name", String(200), nullable=False),
    Column(
        "image_repository_id",
        String(64),
        ForeignKey("image_repositories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    ),
    Column("build_enabled", Boolean, nullable=False, default=False),
    Column("build_agent_id", String(200), nullable=False, default=""),
    Column("github_installation_id", Integer, nullable=False, default=0),
    Column("github_repository_id", Integer, nullable=False, default=0),
    Column("github_repository_full_name", String(300), nullable=False, default=""),
    Column("default_git_branch", String(300), nullable=False, default="main"),
    Column("dockerfile_path", Text, nullable=False, default="Dockerfile"),
    Column("build_context_dir", Text, nullable=False, default="."),
    Column("multi_platform_build_enabled", Boolean, nullable=False, default=False),
    Column("build_platforms", JSON, nullable=False, default=list),
    Column("build_timeout_minutes", Integer, nullable=False, default=10),
    Column("ports", JSON, nullable=False, default=list),
    Column("env", JSON, nullable=False, default=dict),
    Column("volumes", JSON, nullable=False, default=list),
    Column("memory_limit_mb", Integer, nullable=False, default=0),
    Column("cpu_limit", Float, nullable=False, default=0),
    Column("restart_policy", String(80), nullable=False, default="unless-stopped"),
    Column("health_check_port", Integer, nullable=False, default=0),
    Column("health_check_path", Text, nullable=False, default="/"),
    Column("health_check_timeout_seconds", Integer, nullable=False),
    Column("health_check_interval_seconds", Integer, nullable=False),
    Column("health_check_retries", Integer, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

service_networks = Table(
    "service_networks",
    metadata,
    Column("service_id", String(64), ForeignKey("services.id", ondelete="CASCADE"), primary_key=True),
    Column("network_id", String(64), ForeignKey("project_networks.id", ondelete="CASCADE"), primary_key=True),
    Column("position", Integer, nullable=False, default=0),
)

service_environments = Table(
    "service_environments",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("project_id", String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("service_id", String(64), ForeignKey("services.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("environment_name", String(80), nullable=False),
    Column("agent_id", String(200), nullable=False),
    Column("container_base_name", String(200), nullable=False),
    Column("container_name", String(300), nullable=False),
    Column("remark", String(100), nullable=False, default=""),
    Column("ports", JSON, nullable=False, default=list),
    Column("env", JSON, nullable=False, default=dict),
    Column("volumes", JSON, nullable=False, default=list),
    Column("memory_limit_mb", Integer, nullable=False, default=0),
    Column("cpu_limit", Float, nullable=False, default=0),
    Column("restart_policy", String(80), nullable=False, default="unless-stopped"),
    Column("enabled", Boolean, nullable=False, default=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("service_id", "environment_name"),
)

service_environment_networks = Table(
    "service_environment_networks",
    metadata,
    Column("service_environment_id", String(64), ForeignKey("service_environments.id", ondelete="CASCADE"), primary_key=True),
    Column("network_id", String(64), ForeignKey("project_networks.id", ondelete="CASCADE"), primary_key=True),
    Column("position", Integer, nullable=False, default=0),
)

