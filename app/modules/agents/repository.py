from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional, Protocol

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from ...core.config import settings
from ...shared.output import append_limited_output
from .models import agents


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
        values = {
            "device_id": record.device_id,
            "remark": _normalize_remark(record.remark),
            "device_token": record.device_token,
            "token_expires_at": record.token_expires_at,
        }
        with self.session_factory.begin() as session:
            dialect = session.bind.dialect.name
            if dialect == "postgresql":
                statement = postgres_insert(agents).values(**values)
                statement = statement.on_conflict_do_update(
                    index_elements=[agents.c.device_id],
                    set_={key: value for key, value in values.items() if key != "device_id"},
                )
            elif dialect == "sqlite":
                statement = sqlite_insert(agents).values(**values)
                statement = statement.on_conflict_do_update(
                    index_elements=[agents.c.device_id],
                    set_={key: value for key, value in values.items() if key != "device_id"},
                )
            else:
                existing = session.execute(
                    select(agents.c.device_id).where(agents.c.device_id == record.device_id)
                ).first()
                statement = (
                    agents.update()
                    .where(agents.c.device_id == record.device_id)
                    .values(**{key: value for key, value in values.items() if key != "device_id"})
                    if existing
                    else agents.insert().values(**values)
                )
            session.execute(statement)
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

from datetime import datetime, timezone
from typing import List, Optional
from uuid import uuid4

from sqlalchemy import delete, select

from .models import command_results, commands
from .schemas import (
    AgentCommandHistoryItem,
    CommandResultSummary,
    CommandStatusResponse,
    CreateCommandRequest,
)


class PostgresCommandStore:
    def __init__(self, session_factory, output_max_chars: int | None = None) -> None:
        self.session_factory = session_factory
        self.output_max_chars = (
            settings.COMMAND_OUTPUT_MAX_CHARS
            if output_max_chars is None
            else max(0, output_max_chars)
        )

    def create_command(self, req: CreateCommandRequest) -> str:
        task_uuid = str(uuid4())
        with self.session_factory.begin() as session:
            session.execute(
                commands.insert().values(
                    task_uuid=task_uuid,
                    command=req.command,
                    targets=req.targets or [],
                    work_dir=req.workDir,
                    timeout_seconds=req.timeoutSeconds,
                    idempotency_key=req.idempotencyKey,
                    status="Dispatching",
                    created_at=datetime.now(timezone.utc),
                )
            )
        return task_uuid

    def get_command_status(self, task_uuid: str) -> Optional[CommandStatusResponse]:
        with self.session_factory() as session:
            cmd = session.execute(
                select(commands).where(commands.c.task_uuid == task_uuid)
            ).mappings().first()
            if cmd is None:
                return None
            rows = session.execute(
                select(command_results).where(command_results.c.task_uuid == task_uuid)
            ).mappings().all()

        targets = list(cmd["targets"] or [])
        results = [self._result(row) for row in rows if not targets or row["agent_id"] in targets]
        return CommandStatusResponse(
            task_uuid=task_uuid,
            status=cmd["status"],
            results=results,
        )

    def update_result(self, task_uuid: str, agent_id: str, result: CommandResultSummary) -> None:
        with self.session_factory.begin() as session:
            cmd = session.execute(
                select(commands).where(commands.c.task_uuid == task_uuid)
            ).mappings().first()
            if cmd and cmd["targets"] and agent_id not in cmd["targets"]:
                return

            existing = session.execute(
                select(command_results).where(
                    command_results.c.task_uuid == task_uuid,
                    command_results.c.agent_id == agent_id,
                )
            ).mappings().first()

            if existing:
                stdout, _ = append_limited_output(
                    existing["stdout"],
                    result.stdout,
                    self.output_max_chars,
                )
                stderr, _ = append_limited_output(
                    existing["stderr"],
                    result.stderr,
                    self.output_max_chars,
                )
                status = "Finished" if result.status == "Finished" else existing["status"] or result.status
                exit_code = result.exitCode if result.exitCode is not None else existing["exit_code"]
            else:
                stdout, _ = append_limited_output(
                    "",
                    result.stdout,
                    self.output_max_chars,
                )
                stderr, _ = append_limited_output(
                    "",
                    result.stderr,
                    self.output_max_chars,
                )
                status = result.status
                exit_code = result.exitCode

            command_status = cmd["status"] if cmd else "Dispatching"
            if result.status == "Running" and command_status in {"Pending", "Dispatching"}:
                next_status = "Running"
            elif result.status == "Finished":
                next_status = "Succeeded" if exit_code == 0 else "Failed"
            else:
                next_status = command_status

            if cmd:
                session.execute(
                    commands.update()
                    .where(commands.c.task_uuid == task_uuid)
                    .values(status=next_status)
                )
            else:
                session.execute(
                    commands.insert().values(
                        task_uuid=task_uuid,
                        command="",
                        targets=[],
                        work_dir=None,
                        timeout_seconds=30,
                        idempotency_key=None,
                        status=next_status,
                        created_at=datetime.now(timezone.utc),
                    )
                )

            session.execute(
                delete(command_results).where(
                    command_results.c.task_uuid == task_uuid,
                    command_results.c.agent_id == agent_id,
                )
            )
            session.execute(
                command_results.insert().values(
                    task_uuid=task_uuid,
                    agent_id=agent_id,
                    status=status,
                    exit_code=exit_code,
                    stdout=stdout or None,
                    stderr=stderr or None,
                )
            )

    def list_commands_for_agent(self, device_id: str) -> List[AgentCommandHistoryItem]:
        with self.session_factory() as session:
            rows = session.execute(
                select(
                    commands.c.task_uuid.label("task_uuid"),
                    commands.c.command.label("command"),
                    commands.c.created_at.label("created_at"),
                    command_results.c.status.label("result_status"),
                    command_results.c.exit_code.label("exit_code"),
                    command_results.c.stdout.label("stdout"),
                    command_results.c.stderr.label("stderr"),
                )
                .join(command_results, commands.c.task_uuid == command_results.c.task_uuid)
                .where(command_results.c.agent_id == device_id)
                .order_by(commands.c.created_at.desc())
            ).mappings().all()

        items = []
        for row in rows:
            items.append(
                AgentCommandHistoryItem(
                    task_uuid=row["task_uuid"],
                    command=row["command"],
                    status=row["result_status"],
                    exitCode=row["exit_code"],
                    createdAt=row["created_at"],
                    stdout=row["stdout"],
                    stderr=row["stderr"],
                )
            )
        return items

    def _result(self, row) -> CommandResultSummary:
        return CommandResultSummary(
            agent_id=row["agent_id"],
            status=row["status"],
            exitCode=row["exit_code"],
            stdout=row["stdout"],
            stderr=row["stderr"],
        )
