"""Application configuration.

The implementation remains in :mod:`app.config` during the compatibility
window.  New code should import configuration from this module.
"""

from ..config import Settings, settings

__all__ = ["Settings", "settings"]
