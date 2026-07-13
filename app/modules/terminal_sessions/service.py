from __future__ import annotations

from ...infrastructure.database import SessionLocal
from .repository import PostgresTerminalSessionStore


terminal_sessions = PostgresTerminalSessionStore(SessionLocal)

