from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar


current_database_session: ContextVar[object | None] = ContextVar(
    "current_database_session", default=None
)


@contextmanager
def transaction_scope(session_factory):
    active = current_database_session.get()
    if active is not None:
        yield active
        return
    with session_factory.begin() as session:
        token = current_database_session.set(session)
        try:
            yield session
        finally:
            current_database_session.reset(token)


@contextmanager
def read_session_scope(session_factory):
    active = current_database_session.get()
    if active is not None:
        yield active
        return
    with session_factory() as session:
        yield session
