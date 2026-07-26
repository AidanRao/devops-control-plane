from .base import metadata

__all__ = ["SessionLocal", "engine", "metadata"]


def __getattr__(name: str):
    if name in {"SessionLocal", "engine"}:
        from . import session

        return getattr(session, name)
    raise AttributeError(name)
