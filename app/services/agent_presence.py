from __future__ import annotations

import os
import socket
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as postgres_insert

from ..db.schema import agent_presence
from ..tasks.domain import utcnow


class AgentPresenceRepository:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def connected(
        self,
        agent_id: str,
        connection_id: str,
        api_instance_id: str,
        metrics: dict | None = None,
    ) -> None:
        values = {
            "agent_id": agent_id,
            "connection_id": connection_id,
            "api_instance_id": api_instance_id,
            "connected": True,
            "last_heartbeat_at": utcnow(),
            "metrics": dict(metrics or {}),
            "updated_at": utcnow(),
        }
        with self.session_factory.begin() as session:
            if session.bind.dialect.name == "postgresql":
                statement = postgres_insert(agent_presence).values(**values)
                statement = statement.on_conflict_do_update(
                    index_elements=[agent_presence.c.agent_id],
                    set_={key: value for key, value in values.items() if key != "agent_id"},
                )
                session.execute(statement)
            else:
                session.execute(agent_presence.delete().where(agent_presence.c.agent_id == agent_id))
                session.execute(agent_presence.insert().values(**values))

    def heartbeat(self, agent_id: str, connection_id: str, metrics: dict | None) -> None:
        with self.session_factory.begin() as session:
            session.execute(
                agent_presence.update()
                .where(agent_presence.c.agent_id == agent_id)
                .where(agent_presence.c.connection_id == connection_id)
                .values(
                    connected=True,
                    last_heartbeat_at=utcnow(),
                    metrics=dict(metrics or {}),
                    updated_at=utcnow(),
                )
            )

    def disconnected(self, agent_id: str, connection_id: str) -> None:
        with self.session_factory.begin() as session:
            session.execute(
                agent_presence.update()
                .where(agent_presence.c.agent_id == agent_id)
                .where(agent_presence.c.connection_id == connection_id)
                .values(connected=False, updated_at=utcnow())
            )

    def is_online(self, agent_id: str, stale_after_seconds: int = 45) -> bool:
        with self.session_factory() as session:
            row = session.execute(
                select(agent_presence).where(agent_presence.c.agent_id == agent_id)
            ).mappings().first()
        if not row or not row["connected"]:
            return False
        heartbeat = row["last_heartbeat_at"]
        if heartbeat.tzinfo is None:
            heartbeat = heartbeat.replace(tzinfo=utcnow().tzinfo)
        return heartbeat >= utcnow() - timedelta(seconds=stale_after_seconds)


api_instance_id = os.getenv("API_INSTANCE_ID", socket.gethostname())
