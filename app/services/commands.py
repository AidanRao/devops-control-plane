from __future__ import annotations

from typing import List, Optional

from ..db.session import SessionLocal
from ..repositories.commands import PostgresCommandStore
from ..schemas.rest import (
    AgentCommandHistoryItem,
    CommandResultSummary,
    CommandStatusResponse,
    CreateCommandRequest,
)


command_store = PostgresCommandStore(SessionLocal)


def create_command(req: CreateCommandRequest) -> str:
    return command_store.create_command(req)


def get_command_status(task_uuid: str) -> Optional[CommandStatusResponse]:
    return command_store.get_command_status(task_uuid)


def update_result(task_uuid: str, agent_id: str, result: CommandResultSummary) -> None:
    command_store.update_result(task_uuid, agent_id, result)


def list_commands_for_agent(device_id: str) -> List[AgentCommandHistoryItem]:
    return command_store.list_commands_for_agent(device_id)
