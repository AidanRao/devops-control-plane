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

image_registries = Table(
    "image_registries",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("name", String(100), nullable=False),
    Column("registry_type", String(80), nullable=False),
    Column("registry_url", String(500), nullable=False, unique=True),
    Column("auth_config", JSON, nullable=False, default=dict),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

image_namespaces = Table(
    "image_namespaces",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("registry_id", String(64), ForeignKey("image_registries.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("name", String(200), nullable=False),
    Column("username", String(300), nullable=False, default=""),
    Column("password", String(1000), nullable=False, default=""),
    Column("api_client_id", String(300), nullable=False, default=""),
    Column("api_client_secret", String(1000), nullable=False, default=""),
    Column("remark", String(100), nullable=False, default=""),
    Column("is_healthy", Boolean, nullable=False),
    Column("last_checked_at", DateTime(timezone=True), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("registry_id", "name"),
)

image_repositories = Table(
    "image_repositories",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("namespace_id", String(64), ForeignKey("image_namespaces.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("name", String(300), nullable=False),
    Column("remark", String(100), nullable=False, default=""),
    Column("is_healthy", Boolean, nullable=False),
    Column("last_checked_at", DateTime(timezone=True), nullable=False),
    Column("last_synced_at", DateTime(timezone=True), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("namespace_id", "name"),
)

image_tags = Table(
    "image_tags",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("repository_id", String(64), ForeignKey("image_repositories.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("tag", String(300), nullable=False),
    Column("platforms", JSON, nullable=False, default=list),
    Column("synced_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("repository_id", "tag"),
)
