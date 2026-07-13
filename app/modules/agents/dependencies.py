from dataclasses import dataclass
from typing import Any

from fastapi import Request


@dataclass(frozen=True)
class AgentDependencies:
    agent_registry: Any
    terminal_sessions: Any
    connection_manager: Any
    create_command: Any
    get_command_status: Any
    list_commands_for_agent: Any


def get_agent_dependencies(request: Request) -> AgentDependencies:
    from .service import agent_registry
    from .service import (
        create_command,
        get_command_status,
        list_commands_for_agent,
    )
    from ..terminal_sessions.service import terminal_sessions
    from .connection_manager import manager

    return AgentDependencies(
        agent_registry=agent_registry,
        terminal_sessions=terminal_sessions,
        connection_manager=manager,
        create_command=create_command,
        get_command_status=get_command_status,
        list_commands_for_agent=list_commands_for_agent,
    )
