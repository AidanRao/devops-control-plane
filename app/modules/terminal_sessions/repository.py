from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import List, Optional
from uuid import uuid4

from sqlalchemy import delete, func, select

from .models import terminal_replay_chunks, terminal_sessions
from .schemas import TerminalSession, TerminalSessionSnapshot


MAX_REPLAY_CHUNKS = 1000


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _to_iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _parse_timestamp(value: str | datetime) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    else:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


class PostgresTerminalSessionStore:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def create_session(
        self,
        *,
        device_id: str,
        shell: str,
        cwd: str,
        env: Optional[dict[str, str]],
        cols: int,
        rows: int,
        title: str,
    ) -> TerminalSession:
        now = _to_iso(_now())
        session = TerminalSession(
            sessionId=f"ts_{uuid4().hex}",
            deviceId=device_id,
            status="opening",
            title=title or shell.rsplit("/", 1)[-1],
            shell=shell,
            cwd=cwd or None,
            envSummary=deepcopy(env) if env else None,
            cols=cols,
            rows=rows,
            createdAt=now,
            updatedAt=now,
            lastActiveAt=now,
            exitCode=None,
            closeReason=None,
        )
        with self.session_factory.begin() as db:
            db.execute(
                terminal_sessions.insert().values(
                    session_id=session.sessionId,
                    device_id=session.deviceId,
                    status=session.status,
                    title=session.title,
                    shell=session.shell,
                    cwd=session.cwd,
                    env_summary=session.envSummary,
                    cols=session.cols,
                    rows=session.rows,
                    created_at=_parse_timestamp(session.createdAt),
                    updated_at=_parse_timestamp(session.updatedAt),
                    last_active_at=_parse_timestamp(session.lastActiveAt),
                    exit_code=session.exitCode,
                    close_reason=session.closeReason,
                    agent_session_ref=None,
                    shell_pid=None,
                )
            )
        return session

    def list_sessions_for_device(self, device_id: str) -> List[TerminalSession]:
        with self.session_factory() as db:
            rows = db.execute(
                select(terminal_sessions)
                .where(terminal_sessions.c.device_id == device_id)
                .where(terminal_sessions.c.status != "closed")
                .order_by(terminal_sessions.c.created_at.desc())
            ).mappings().all()
            return [self._session(row) for row in rows]

    def get_session(self, session_id: str) -> Optional[TerminalSession]:
        row = self._get_row(session_id)
        return self._session(row) if row else None

    def get_snapshot(self, session_id: str) -> Optional[TerminalSessionSnapshot]:
        session = self.get_session(session_id)
        if session is None:
            return None
        return TerminalSessionSnapshot(
            session=session,
            capabilities={
                "resize": True,
                "signal": True,
                "reconnect": True,
                "binaryChunk": False,
            },
            seq=self.latest_seq(session_id),
            connectedClients=0,
        )

    def latest_seq(self, session_id: str) -> int:
        with self.session_factory() as db:
            value = db.execute(
                select(func.max(terminal_replay_chunks.c.seq)).where(
                    terminal_replay_chunks.c.session_id == session_id
                )
            ).scalar()
        return int(value or 0)

    def update_session_title(self, session_id: str, title: str) -> TerminalSession:
        session = self._require(session_id)
        session.title = title or session.title
        session.updatedAt = _to_iso(_now())
        self._save_session(session)
        return session

    def mark_opening(self, session_id: str) -> TerminalSession:
        session = self._require(session_id)
        session.status = "opening"
        session.updatedAt = _to_iso(_now())
        self._save_session(session)
        return session

    def mark_closing(self, session_id: str, reason: Optional[str] = None) -> TerminalSession:
        session = self._require(session_id)
        session.status = "closing"
        session.closeReason = reason
        session.updatedAt = _to_iso(_now())
        self._save_session(session)
        return session

    def mark_opened(
        self,
        *,
        session_id: str,
        agent_session_ref: str,
        shell_pid: int,
        cwd: str,
        title: str,
    ) -> TerminalSession:
        session = self._require(session_id)
        session.status = "open"
        session.cwd = cwd or session.cwd
        session.title = title or session.title
        session.updatedAt = _to_iso(_now())
        session.lastActiveAt = session.updatedAt
        self._save_session(session, agent_session_ref=agent_session_ref, shell_pid=shell_pid)
        return session

    def append_output_chunk(
        self,
        *,
        session_id: str,
        seq: int,
        stream: str,
        data: str,
        cwd: str,
        title: str,
        is_binary: bool,
    ) -> dict:
        session = self._require(session_id)
        payload = {
            "sessionId": session_id,
            "seq": int(seq),
            "stream": stream,
            "data": data,
            "cwd": cwd or session.cwd or "",
            "title": title or session.title,
            "isBinary": bool(is_binary),
        }
        session.cwd = payload["cwd"] or session.cwd
        session.title = payload["title"] or session.title
        session.updatedAt = _to_iso(_now())
        session.lastActiveAt = session.updatedAt

        with self.session_factory.begin() as db:
            self._save_session_in_tx(db, session)
            db.execute(
                delete(terminal_replay_chunks).where(
                    terminal_replay_chunks.c.session_id == session_id,
                    terminal_replay_chunks.c.seq == int(seq),
                )
            )
            db.execute(
                terminal_replay_chunks.insert().values(
                    session_id=session_id,
                    seq=int(seq),
                    stream=stream,
                    data=data,
                    cwd=payload["cwd"],
                    title=payload["title"],
                    is_binary=bool(is_binary),
                )
            )
            rows = db.execute(
                select(terminal_replay_chunks.c.seq)
                .where(terminal_replay_chunks.c.session_id == session_id)
                .order_by(terminal_replay_chunks.c.seq.desc())
                .offset(MAX_REPLAY_CHUNKS)
            ).all()
            stale_seq = [row[0] for row in rows]
            if stale_seq:
                db.execute(
                    delete(terminal_replay_chunks).where(
                        terminal_replay_chunks.c.session_id == session_id,
                        terminal_replay_chunks.c.seq.in_(stale_seq),
                    )
                )
        return payload

    def apply_state(
        self,
        *,
        session_id: str,
        status: str,
        title: str,
        cwd: str,
        cols: int,
        rows: int,
        seq: int,
        updated_at: Optional[str],
    ) -> TerminalSession:
        session = self._require(session_id)
        session.status = status
        session.title = title or session.title
        session.cwd = cwd or session.cwd
        session.cols = cols
        session.rows = rows
        session.updatedAt = updated_at or _to_iso(_now())
        session.lastActiveAt = session.updatedAt
        self._save_session(session)
        return session

    def mark_closed(self, session_id: str, exit_code: Optional[int], reason: str) -> TerminalSession:
        session = self._require(session_id)
        session.status = "closed"
        session.exitCode = exit_code
        session.closeReason = reason
        session.updatedAt = _to_iso(_now())
        session.lastActiveAt = session.updatedAt
        self._save_session(session)
        return session

    def mark_error(self, session_id: str, message: str) -> TerminalSession:
        session = self._require(session_id)
        session.status = "error"
        session.closeReason = message
        session.updatedAt = _to_iso(_now())
        session.lastActiveAt = session.updatedAt
        self._save_session(session)
        return session

    def replay_after(self, session_id: str, after_seq: int) -> List[dict]:
        with self.session_factory() as db:
            rows = db.execute(
                select(terminal_replay_chunks)
                .where(terminal_replay_chunks.c.session_id == session_id)
                .where(terminal_replay_chunks.c.seq > int(after_seq))
                .order_by(terminal_replay_chunks.c.seq)
            ).mappings().all()
        return [
            {
                "sessionId": row["session_id"],
                "seq": row["seq"],
                "stream": row["stream"],
                "data": row["data"],
                "cwd": row["cwd"],
                "title": row["title"],
                "isBinary": row["is_binary"],
            }
            for row in rows
        ]

    def _get_row(self, session_id: str):
        with self.session_factory() as db:
            return db.execute(
                select(terminal_sessions).where(terminal_sessions.c.session_id == session_id)
            ).mappings().first()

    def _require(self, session_id: str) -> TerminalSession:
        session = self.get_session(session_id)
        if session is None:
            raise KeyError(session_id)
        return session

    def _save_session(
        self,
        session: TerminalSession,
        agent_session_ref: Optional[str] = None,
        shell_pid: Optional[int] = None,
    ) -> None:
        with self.session_factory.begin() as db:
            self._save_session_in_tx(db, session, agent_session_ref, shell_pid)

    def _save_session_in_tx(
        self,
        db,
        session: TerminalSession,
        agent_session_ref: Optional[str] = None,
        shell_pid: Optional[int] = None,
    ) -> None:
        existing = db.execute(
            select(terminal_sessions).where(terminal_sessions.c.session_id == session.sessionId)
        ).mappings().first()
        values = {
            "device_id": session.deviceId,
            "status": session.status,
            "title": session.title,
            "shell": session.shell,
            "cwd": session.cwd,
            "env_summary": session.envSummary,
            "cols": session.cols,
            "rows": session.rows,
            "created_at": _parse_timestamp(session.createdAt),
            "updated_at": _parse_timestamp(session.updatedAt),
            "last_active_at": _parse_timestamp(session.lastActiveAt),
            "exit_code": session.exitCode,
            "close_reason": session.closeReason,
        }
        if agent_session_ref is not None:
            values["agent_session_ref"] = agent_session_ref
        if shell_pid is not None:
            values["shell_pid"] = shell_pid
        if existing:
            db.execute(
                terminal_sessions.update()
                .where(terminal_sessions.c.session_id == session.sessionId)
                .values(**values)
            )
        else:
            db.execute(terminal_sessions.insert().values(session_id=session.sessionId, **values))

    def _session(self, row) -> TerminalSession:
        return TerminalSession(
            sessionId=row["session_id"],
            deviceId=row["device_id"],
            status=row["status"],
            title=row["title"],
            shell=row["shell"],
            cwd=row["cwd"],
            envSummary=row["env_summary"],
            cols=row["cols"],
            rows=row["rows"],
            createdAt=_to_iso(row["created_at"]),
            updatedAt=_to_iso(row["updated_at"]),
            lastActiveAt=_to_iso(row["last_active_at"]),
            exitCode=row["exit_code"],
            closeReason=row["close_reason"],
        )
