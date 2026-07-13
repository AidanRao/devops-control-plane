"""Shared SQLAlchemy metadata for module-owned table definitions."""

from sqlalchemy import MetaData


metadata = MetaData()

__all__ = ["metadata"]
