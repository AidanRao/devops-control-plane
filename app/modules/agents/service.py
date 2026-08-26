from __future__ import annotations

import os
import socket
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as postgres_insert

from .models import agent_presence
from ...shared.utils import utcnow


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

from datetime import datetime
from typing import List, Optional

from ...infrastructure.database import SessionLocal
from .repository import AgentRecord, AgentRepository, PostgresAgentRepository
from .schemas import SystemInfo


class AgentRegistryService:
    def __init__(self, repository: AgentRepository) -> None:
        self.repository = repository

    def ensure_agent(self, device_id: str, system: SystemInfo) -> AgentRecord:
        existing = self.repository.get_agent(device_id)
        record = existing or AgentRecord(
            device_id=device_id,
            os_family=system.osFamily,
            os_name=system.osName,
            os_version=system.osVersion,
            kernel_version=system.kernelVersion,
            architecture=system.architecture,
        )
        record.os_family = system.osFamily
        record.os_name = system.osName
        record.os_version = system.osVersion
        record.kernel_version = system.kernelVersion
        record.architecture = system.architecture
        return self.repository.save_agent(record)

    def get_agent(self, device_id: str) -> Optional[AgentRecord]:
        return self.repository.get_agent(device_id)

    def list_agents(self) -> List[AgentRecord]:
        return self.repository.list_agents()

    def get_remark(self, device_id: str) -> Optional[str]:
        record = self.repository.get_agent(device_id)
        return record.remark if record else None

    def set_remark(self, device_id: str, remark: Optional[str]) -> Optional[str]:
        record = self.repository.get_agent(device_id)
        if record is None:
            raise ValueError("agent must connect before its remark can be updated")
        record.remark = (remark or "").strip() or None
        self.repository.save_agent(record)
        return record.remark

    def upsert_device_token(
        self, device_id: str, token: str, expires_at: datetime
    ) -> AgentRecord:
        record = self.repository.get_agent(device_id)
        if record is None:
            raise ValueError("agent must be registered before issuing a device token")
        record.device_token = token
        record.token_expires_at = expires_at
        return self.repository.save_agent(record)


agent_repository = PostgresAgentRepository(SessionLocal)
agent_registry = AgentRegistryService(agent_repository)

from typing import List, Optional

from ...infrastructure.database import SessionLocal
from .repository import PostgresCommandStore
from .schemas import (
    AgentCommandHistoryItem,
    CommandResultSummary,
    CommandStatusResponse,
    CreateCommandRequest,
)


command_store = PostgresCommandStore(SessionLocal)


def create_command(req: CreateCommandRequest, resolved_targets: List[str]) -> str:
    return command_store.create_command(req, resolved_targets)


def get_command_status(task_uuid: str) -> Optional[CommandStatusResponse]:
    return command_store.get_command_status(task_uuid)


def update_result(task_uuid: str, agent_id: str, result: CommandResultSummary) -> None:
    command_store.update_result(task_uuid, agent_id, result)


def list_commands_for_agent(device_id: str) -> List[AgentCommandHistoryItem]:
    return command_store.list_commands_for_agent(device_id)
