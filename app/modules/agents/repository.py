from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional, Protocol

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from ...core.config import settings
from .models import agents


@dataclass
class AgentRecord:
    device_id: str
    os_family: str
    os_name: str
    os_version: str
    kernel_version: str
    architecture: str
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
            "os_family": record.os_family,
            "os_name": record.os_name,
            "os_version": record.os_version,
            "kernel_version": record.kernel_version,
            "architecture": record.architecture,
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
            os_family=row["os_family"],
            os_name=row["os_name"],
            os_version=row["os_version"],
            kernel_version=row["kernel_version"],
            architecture=row["architecture"],
            remark=row["remark"],
            device_token=row["device_token"],
            token_expires_at=token_expires_at,
        )


def _normalize_remark(value: Optional[str]) -> Optional[str]:
    text = (value or "").strip()
    return text or None

from datetime import datetime, timedelta, timezone
from typing import List, Optional
from uuid import uuid4

from sqlalchemy import select

from .models import agent_command_requests, agent_commands
from ..workflows.models import execution_log_streams
from ..workflows.repository import PostgresWorkflowRepository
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
        self.workflow_repository = PostgresWorkflowRepository(
            session_factory,
            log_max_chars=self.output_max_chars,
        )

    def create_command(
        self,
        req: CreateCommandRequest,
        resolved_targets: List[str] | None = None,
    ) -> str:
        if req.idempotencyKey:
            with self.session_factory() as session:
                existing = session.scalar(
                    select(agent_command_requests.c.id).where(
                        agent_command_requests.c.idempotency_key
                        == req.idempotencyKey
                    )
                )
                if existing is not None:
                    return str(existing)
        task_uuid = str(uuid4())
        targets = list(dict.fromkeys(resolved_targets if resolved_targets is not None else req.targets))
        now = datetime.now(timezone.utc)
        with self.session_factory.begin() as session:
            session.execute(
                agent_command_requests.insert().values(
                    id=task_uuid,
                    command=req.command,
                    targets=targets,
                    work_dir=req.workDir,
                    timeout_seconds=req.timeoutSeconds,
                    idempotency_key=req.idempotencyKey,
                    created_at=now,
                )
            )
            for agent_id in targets:
                command_id = str(uuid4())
                stream_id = str(uuid4())
                session.execute(
                    execution_log_streams.insert().values(
                        id=stream_id,
                        status="Open",
                        retained_chars=0,
                        truncated_before_cursor=None,
                        latest_cursor=-1,
                        created_at=now,
                        updated_at=now,
                        finished_at=None,
                    )
                )
                session.execute(
                    agent_commands.insert().values(
                        id=command_id,
                        request_id=task_uuid,
                        external_id=task_uuid,
                        workflow_node_attempt_id=None,
                        log_stream_id=stream_id,
                        agent_id=agent_id,
                        event="command.push",
                        operation="manual.shell.command",
                        payload={
                            "command": req.command,
                            "workDir": req.workDir,
                            "timeoutSeconds": req.timeoutSeconds,
                        },
                        encrypted_payload=None,
                        status="Pending",
                        attempt=1,
                        delivery_count=1,
                        deadline=now + timedelta(seconds=req.timeoutSeconds),
                        result={},
                        created_at=now,
                        updated_at=now,
                        delivered_at=now,
                        finished_at=None,
                    )
                )
        return task_uuid

    def get_command_status(self, task_uuid: str) -> Optional[CommandStatusResponse]:
        with self.session_factory() as session:
            request = session.execute(
                select(agent_command_requests).where(
                    agent_command_requests.c.id == task_uuid
                )
            ).mappings().first()
            if request is None:
                return None
            rows = session.execute(
                select(agent_commands).where(agent_commands.c.request_id == task_uuid)
            ).mappings().all()
        results = [self._result(row) for row in rows]
        return CommandStatusResponse(
            task_uuid=task_uuid,
            status=self._aggregate_status(rows),
            results=results,
        )

    def update_result(self, task_uuid: str, agent_id: str, result: CommandResultSummary) -> None:
        from .commands import AgentCommandStore

        store = AgentCommandStore(
            self.session_factory,
            output_max_chars=self.output_max_chars,
        )
        store.append_command_chunk(
            task_uuid,
            {
                "agentId": agent_id,
                "seq": int(datetime.now(timezone.utc).timestamp() * 1_000_000),
                "stdoutChunk": result.stdout or "",
                "stderrChunk": result.stderr or "",
                "isFinal": result.status == "Finished",
                "exitCode": result.exitCode,
            },
        )

    def list_commands_for_agent(self, device_id: str) -> List[AgentCommandHistoryItem]:
        with self.session_factory() as session:
            rows = session.execute(
                    select(
                    agent_command_requests.c.id.label("task_uuid"),
                    agent_command_requests.c.command.label("command"),
                    agent_command_requests.c.created_at.label("created_at"),
                    agent_commands,
                )
                .join(
                    agent_commands,
                    agent_command_requests.c.id == agent_commands.c.request_id,
                )
                .where(agent_commands.c.agent_id == device_id)
                .order_by(agent_command_requests.c.created_at.desc())
            ).mappings().all()

        items = []
        for row in rows:
            items.append(
                AgentCommandHistoryItem(
                    task_uuid=row["task_uuid"],
                    command=row["command"],
                    status=row["status"],
                    exitCode=dict(row.get("result") or {}).get("exitCode"),
                    createdAt=row["created_at"],
                    stdout=self._output(row)[0] or None,
                    stderr=self._output(row)[1] or None,
                )
            )
        return items

    def _result(self, row) -> CommandResultSummary:
        stdout, stderr = self._output(row)
        return CommandResultSummary(
            agent_id=row["agent_id"],
            status=row["status"],
            exitCode=dict(row.get("result") or {}).get("exitCode"),
            stdout=stdout or None,
            stderr=stderr or None,
        )

    def _output(self, row) -> tuple[str, str]:
        stream_id = row.get("log_stream_id")
        if not stream_id:
            return "", ""
        output = self.workflow_repository.read_log_events(
            str(stream_id), after_cursor=-1, limit=100000
        ) or {"items": []}
        return (
            "".join(
                item["data"] for item in output["items"] if item["channel"] == "stdout"
            ),
            "".join(
                item["data"] for item in output["items"] if item["channel"] == "stderr"
            ),
        )

    @staticmethod
    def _aggregate_status(rows) -> str:
        if not rows:
            return "Dispatching"
        statuses = {str(row["status"]) for row in rows}
        if statuses <= {"Succeeded"}:
            return "Succeeded"
        if statuses & {"Pending", "Delivered", "Running"}:
            return "Running"
        return "Failed"
