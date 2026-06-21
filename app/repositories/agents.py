from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional, Protocol

from sqlalchemy import delete, select

from ..db.schema import agents


@dataclass
class AgentRecord:
    device_id: str
    remark: Optional[str] = None
    device_token: Optional[str] = None
    token_expires_at: Optional[datetime] = None


class AgentRepository(Protocol):
    def list_agents(self) -> List[AgentRecord]:
        ...

    def get_agent(self, device_id: str) -> Optional[AgentRecord]:
        ...

    def save_agent(self, record: AgentRecord) -> AgentRecord:
        ...


class PostgresAgentRepository:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def list_agents(self) -> List[AgentRecord]:
        with self.session_factory() as session:
            rows = session.execute(select(agents).order_by(agents.c.device_id)).mappings().all()
            return [self._record(row) for row in rows]

    def get_agent(self, device_id: str) -> Optional[AgentRecord]:
        if not device_id:
            return None
        with self.session_factory() as session:
            row = session.execute(
                select(agents).where(agents.c.device_id == device_id)
            ).mappings().first()
            return self._record(row) if row else None

    def save_agent(self, record: AgentRecord) -> AgentRecord:
        with self.session_factory.begin() as session:
            session.execute(delete(agents).where(agents.c.device_id == record.device_id))
            session.execute(
                agents.insert().values(
                    device_id=record.device_id,
                    remark=_normalize_remark(record.remark),
                    device_token=record.device_token,
                    token_expires_at=record.token_expires_at,
                )
            )
        record.remark = _normalize_remark(record.remark)
        return record

    def _record(self, row) -> AgentRecord:
        token_expires_at = row["token_expires_at"]
        if token_expires_at is not None and token_expires_at.tzinfo is None:
            token_expires_at = token_expires_at.replace(tzinfo=timezone.utc)
        return AgentRecord(
            device_id=row["device_id"],
            remark=row["remark"],
            device_token=row["device_token"],
            token_expires_at=token_expires_at,
        )


def _normalize_remark(value: Optional[str]) -> Optional[str]:
    text = (value or "").strip()
    return text or None
