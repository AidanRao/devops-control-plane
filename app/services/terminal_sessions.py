from __future__ import annotations

from ..db.session import SessionLocal
from ..repositories.terminal_sessions import PostgresTerminalSessionStore


terminal_sessions = PostgresTerminalSessionStore(SessionLocal)
