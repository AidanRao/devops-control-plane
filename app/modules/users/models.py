from sqlalchemy import Column, DateTime, String, Table

from ...infrastructure.database.base import metadata


users = Table(
    "users",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("sso_user_id", String(200), nullable=False, unique=True, index=True),
    Column("email", String(320), nullable=True),
    Column("username", String(200), nullable=True),
    Column("avatar_url", String(1000), nullable=True),
    Column("last_login_at", DateTime(timezone=True), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
