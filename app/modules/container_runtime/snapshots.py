from __future__ import annotations

import asyncio
from copy import deepcopy
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Literal, Protocol

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .domain import (
    ContainerImageBuildMetadata,
    ContainerPortMapping,
    ContainerResourceUsage,
    ContainerRuntimeStatus,
)
from .models import container_runtime_snapshots


class ContainerRuntimeSnapshotStore(Protocol):
    async def get(self, service_environment_id: str) -> ContainerRuntimeStatus | None:
        ...

    async def save(self, service_environment_id: str, status: ContainerRuntimeStatus) -> None:
        ...

    async def invalidate(self, service_environment_id: str) -> None:
        ...

    async def delete_except(self, service_environment_ids: set[str]) -> None:
        ...


class InMemoryContainerRuntimeSnapshotStore:
    def __init__(self) -> None:
        self._snapshots: dict[str, ContainerRuntimeStatus] = {}
        self._lock = asyncio.Lock()

    async def get(self, service_environment_id: str) -> ContainerRuntimeStatus | None:
        async with self._lock:
            value = self._snapshots.get(service_environment_id)
            return deepcopy(value) if value is not None else None

    async def save(self, service_environment_id: str, status: ContainerRuntimeStatus) -> None:
        if status.sampled_at is None:
            raise ValueError("container runtime snapshot requires sampled_at")
        async with self._lock:
            current = self._snapshots.get(service_environment_id)
            if (
                current is not None
                and current.sampled_at is not None
                and _aware_utc(current.sampled_at) > _aware_utc(status.sampled_at)
            ):
                return
            self._snapshots[service_environment_id] = deepcopy(status)

    async def invalidate(self, service_environment_id: str) -> None:
        async with self._lock:
            self._snapshots.pop(service_environment_id, None)

    async def delete_except(self, service_environment_ids: set[str]) -> None:
        async with self._lock:
            self._snapshots = {
                key: value
                for key, value in self._snapshots.items()
                if key in service_environment_ids
            }


class PostgresContainerRuntimeSnapshotStore:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    async def get(self, service_environment_id: str) -> ContainerRuntimeStatus | None:
        def load():
            with self.session_factory() as session:
                return session.execute(
                    select(container_runtime_snapshots).where(
                        container_runtime_snapshots.c.service_environment_id
                        == service_environment_id,
                    )
                ).mappings().one_or_none()

        row = await asyncio.to_thread(load)
        if row is None:
            return None
        return status_from_payload(
            dict(row["payload"] or {}),
            agent_id=str(row["agent_id"]),
            container_name=str(row["container_name"]),
            sampled_at=_aware_utc(row["sampled_at"]),
            data_source="snapshot",
        )

    async def save(self, service_environment_id: str, status: ContainerRuntimeStatus) -> None:
        if status.sampled_at is None:
            raise ValueError("container runtime snapshot requires sampled_at")
        values = {
            "service_environment_id": service_environment_id,
            "agent_id": status.agent_id,
            "container_name": status.container_name,
            "sampled_at": status.sampled_at,
            "payload": status_to_payload(status),
        }

        def persist() -> None:
            with self.session_factory.begin() as session:
                dialect = session.bind.dialect.name
                if dialect == "postgresql":
                    insert = postgresql_insert
                elif dialect == "sqlite":
                    insert = sqlite_insert
                else:
                    raise RuntimeError(
                        f"unsupported snapshot store dialect: {dialect}"
                    )
                statement = insert(container_runtime_snapshots).values(**values)
                statement = statement.on_conflict_do_update(
                    index_elements=[
                        container_runtime_snapshots.c.service_environment_id,
                    ],
                    set_={
                        "sampled_at": statement.excluded.sampled_at,
                        "agent_id": statement.excluded.agent_id,
                        "container_name": statement.excluded.container_name,
                        "payload": statement.excluded.payload,
                    },
                    where=(
                        statement.excluded.sampled_at
                        >= container_runtime_snapshots.c.sampled_at
                    ),
                )
                session.execute(statement)

        await asyncio.to_thread(persist)

    async def invalidate(self, service_environment_id: str) -> None:
        def remove() -> None:
            with self.session_factory.begin() as session:
                session.execute(
                    delete(container_runtime_snapshots).where(
                        container_runtime_snapshots.c.service_environment_id
                        == service_environment_id,
                    )
                )

        await asyncio.to_thread(remove)

    async def delete_except(self, service_environment_ids: set[str]) -> None:
        def remove() -> None:
            with self.session_factory.begin() as session:
                statement = delete(container_runtime_snapshots)
                if service_environment_ids:
                    statement = statement.where(
                        container_runtime_snapshots.c.service_environment_id.not_in(
                            sorted(service_environment_ids)
                        )
                    )
                session.execute(statement)

        await asyncio.to_thread(remove)


def status_to_payload(status: ContainerRuntimeStatus) -> dict:
    return {
        "exists": status.exists,
        "running": status.running,
        "status": status.status,
        "image": status.image,
        "command": status.command,
        "started_at": status.started_at,
        "finished_at": status.finished_at,
        "restart_count": status.restart_count,
        "env": dict(status.env),
        "ports": [asdict(port) for port in status.ports],
        "resources": asdict(status.resources) if status.resources is not None else None,
        "image_build": asdict(status.image_build) if status.image_build is not None else None,
    }


def status_from_payload(
    payload: dict,
    *,
    agent_id: str,
    container_name: str,
    sampled_at: datetime,
    data_source: Literal["snapshot", "live"],
) -> ContainerRuntimeStatus:
    resources = payload.get("resources")
    image_build = payload.get("image_build")
    return ContainerRuntimeStatus(
        agent_id=agent_id,
        container_name=container_name,
        exists=bool(payload.get("exists")),
        running=bool(payload.get("running")),
        status=str(payload.get("status") or "Unknown"),
        image=str(payload.get("image") or ""),
        command=str(payload.get("command") or ""),
        started_at=str(payload.get("started_at") or ""),
        finished_at=str(payload.get("finished_at") or ""),
        restart_count=int(payload.get("restart_count") or 0),
        env={str(key): str(value) for key, value in dict(payload.get("env") or {}).items()},
        ports=[
            ContainerPortMapping(
                private_port=str(item.get("private_port") or ""),
                type=str(item.get("type") or "tcp"),
                public_address=str(item.get("public_address") or ""),
                public_port=str(item.get("public_port") or ""),
            )
            for item in list(payload.get("ports") or [])
        ],
        resources=ContainerResourceUsage(**resources) if resources is not None else None,
        image_build=(
            ContainerImageBuildMetadata(**image_build) if image_build is not None else None
        ),
        sampled_at=sampled_at,
        data_source=data_source,
        is_stale=False,
    )


def _aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
