from .base import metadata

__all__ = ["SessionLocal", "engine", "init_database", "metadata"]


def __getattr__(name: str):
    if name in {"SessionLocal", "engine", "init_database"}:
        from . import session

        return getattr(session, name)
    raise AttributeError(name)
