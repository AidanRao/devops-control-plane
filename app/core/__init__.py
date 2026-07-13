"""Cross-cutting application concerns with no business-module dependencies."""

from .config import Settings, settings

__all__ = ["Settings", "settings"]
